"""
Google Drive service for uploading interview exports.
"""
import os
import json
import logging
from typing import Optional
from pathlib import Path
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class DriveService:
    """Service for uploading files to Google Drive."""
    
    def __init__(self):
        self.credentials_path = settings.google_credentials_path
        self.folder_id = settings.google_drive_folder_id
        self._service = None
    
    def _get_service(self):
        """Get or create Google Drive service."""
        if self._service is not None:
            return self._service
        
        try:
            credentials = service_account.Credentials.from_service_account_file(
                self.credentials_path,
                scopes=['https://www.googleapis.com/auth/drive.file']
            )
            self._service = build('drive', 'v3', credentials=credentials)
            return self._service
        except Exception as e:
            logger.error(f"Failed to initialize Drive service: {e}")
            return None
    
    async def upload_json(
        self,
        data: dict,
        filename: str,
        folder_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Upload JSON data to Google Drive.
        
        Args:
            data: Dictionary to upload as JSON
            filename: Name for the file
            folder_id: Optional folder ID (uses default if not provided)
        
        Returns:
            File ID if successful, None otherwise
        """
        service = self._get_service()
        if not service:
            logger.warning("Drive service not available, skipping upload")
            return None
        
        try:
            # Create temporary JSON file
            temp_path = Path(f"/tmp/{filename}")
            with open(temp_path, 'w') as f:
                json.dump(data, f, indent=2, default=str)
            
            # File metadata
            file_metadata = {
                'name': filename,
                'mimeType': 'application/json'
            }
            
            # Add to folder if specified
            target_folder = folder_id or self.folder_id
            if target_folder:
                file_metadata['parents'] = [target_folder]
            
            # Upload
            media = MediaFileUpload(
                str(temp_path),
                mimetype='application/json'
            )
            
            file = service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id, webViewLink'
            ).execute()
            
            # Clean up temp file
            temp_path.unlink()
            
            file_id = file.get('id')
            logger.info(f"Uploaded to Drive: {filename} (ID: {file_id})")
            
            return file_id
            
        except Exception as e:
            logger.error(f"Failed to upload to Drive: {e}")
            return None
    
    async def upload_audio_folder(
        self,
        session_id: str,
        audio_folder: str
    ) -> Optional[str]:
        """
        Upload all audio files from a session to Drive.
        
        Args:
            session_id: Interview session ID
            audio_folder: Path to audio folder
        
        Returns:
            Folder ID if successful
        """
        service = self._get_service()
        if not service:
            return None
        
        try:
            # Create folder for this session
            folder_metadata = {
                'name': f'interview_{session_id}',
                'mimeType': 'application/vnd.google-apps.folder'
            }
            
            if self.folder_id:
                folder_metadata['parents'] = [self.folder_id]
            
            folder = service.files().create(
                body=folder_metadata,
                fields='id'
            ).execute()
            
            folder_id = folder.get('id')
            
            # Upload each audio file
            audio_path = Path(audio_folder)
            for audio_file in audio_path.glob('*.wav'):
                media = MediaFileUpload(
                    str(audio_file),
                    mimetype='audio/wav'
                )
                
                file_metadata = {
                    'name': audio_file.name,
                    'parents': [folder_id]
                }
                
                service.files().create(
                    body=file_metadata,
                    media_body=media
                ).execute()
            
            logger.info(f"Uploaded audio folder to Drive: {folder_id}")
            return folder_id
            
        except Exception as e:
            logger.error(f"Failed to upload audio folder: {e}")
            return None
    
    async def create_interview_export(
        self,
        session_id: str,
        export_data: dict,
        audio_folder: Optional[str] = None
    ) -> dict:
        """
        Create complete interview export on Drive.
        
        Args:
            session_id: Interview session ID
            export_data: Interview export data
            audio_folder: Optional path to audio files
        
        Returns:
            Dict with file IDs
        """
        result = {
            "json_file_id": None,
            "audio_folder_id": None,
            "success": False
        }
        
        # Upload JSON export
        json_filename = f"interview_{session_id}_export.json"
        result["json_file_id"] = await self.upload_json(export_data, json_filename)
        
        # Upload audio if path provided
        if audio_folder:
            result["audio_folder_id"] = await self.upload_audio_folder(
                session_id, audio_folder
            )
        
        result["success"] = result["json_file_id"] is not None
        
        return result


# Singleton instance
_drive_service: Optional[DriveService] = None


def get_drive_service() -> DriveService:
    """Get singleton DriveService instance."""
    global _drive_service
    
    if _drive_service is None:
        _drive_service = DriveService()
    
    return _drive_service
