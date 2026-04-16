"""
Audio storage service for saving and managing audio files using AWS S3.
"""
import os
import uuid
import logging
from datetime import datetime
from typing import Optional, Tuple
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from botocore.config import Config

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class StorageService:
    """Service for managing audio file storage on S3."""
    
    def __init__(self):
        self.bucket_name = settings.s3_bucket_name
        self.region_name = settings.aws_region_name
        
        # Boto3 client with signature v4 for presigned URLs
        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
            region_name=self.region_name,
            config=Config(signature_version='s3v4')
        )
    
    def generate_presigned_upload_url(
        self,
        tenant_id: str,
        session_id: str,
        question_id: str,
        file_extension: str = "webm",
        expiration: int = 300
    ) -> dict:
        """
        Generate a strictly-scoped presigned URL for direct S3 upload.
        Restricts by MIME type and Content-Length.
        
        Args:
            tenant_id: ID of the tenant/organization
            session_id: Interview session ID
            question_id: Specific question ID
            file_extension: File extension (webm or wav)
            expiration: URL expiration in seconds (default 5 mins)
            
        Returns:
            Dict containing 'url' and fields for POST request, plus the object 'key'
        """
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        object_name = f"{tenant_id}/{session_id}/{question_id}_{timestamp}.{file_extension}"
        
        # Max audio size limit (e.g., 20 MB)
        max_size = settings.max_audio_size_mb * 1024 * 1024
        content_type = "audio/webm" if file_extension == "webm" else "audio/wav"
        
        try:
            # Generate a presigned POST URL with strict conditions
            response = self.s3_client.generate_presigned_post(
                Bucket=self.bucket_name,
                Key=object_name,
                Fields={
                    "Content-Type": content_type
                },
                Conditions=[
                    ["starts-with", "$Content-Type", "audio/"],
                    ["content-length-range", 1, max_size]
                ],
                ExpiresIn=expiration
            )
            
            # Embed the generated key to return back for saving to DB later
            response["key"] = object_name
            response["bucket"] = self.bucket_name
            return response
            
        except ClientError as e:
            logger.error(f"Failed to generate presigned URL: {e}")
            raise StorageError(f"Could not generate upload URL: {e}")

    def get_public_url(self, key: str) -> str:
        """Returns the public HTTPS URL for an S3 object"""
        return f"https://{self.bucket_name}.s3.{self.region_name}.amazonaws.com/{key}"


class StorageError(Exception):
    """Custom exception for storage errors."""
    pass


# Singleton instance
_storage_service: Optional[StorageService] = None


def get_storage_service() -> StorageService:
    """Get singleton StorageService instance."""
    global _storage_service
    
    if _storage_service is None:
        _storage_service = StorageService()
    
    return _storage_service
