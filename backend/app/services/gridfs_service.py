"""
GridFS storage service for storing audio files in MongoDB.
"""
import logging
from datetime import datetime
from typing import Optional, Tuple
from io import BytesIO
from beanie import PydanticObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from app.config import get_settings
from app.core.database import get_database

logger = logging.getLogger(__name__)
settings = get_settings()

# Global GridFS bucket
_gridfs_bucket = None


async def get_gridfs_bucket() -> AsyncIOMotorGridFSBucket:
    """Get or create GridFS bucket."""
    global _gridfs_bucket
    
    if _gridfs_bucket is None:
        db = await get_database()
        _gridfs_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="audio")
        logger.info("GridFS bucket initialized: audio")
    
    return _gridfs_bucket


class GridFSStorageService:
    """Service for storing audio files in MongoDB GridFS."""
    
    async def save_audio(self, *args, **kwargs):
        raise NotImplementedError("Deprecated in V2")
    async def get_audio(self, *args, **kwargs):
        return None
    async def get_audio_by_answer(self, *args, **kwargs):
        return None
    async def delete_audio(self, *args, **kwargs):
        return True
    async def delete_session_audio(self, *args, **kwargs):
        return 0
    async def update_transcription(self, *args, **kwargs):
        return True
    async def get_session_stats(self, *args, **kwargs):
        return {}


# Singleton instance
_gridfs_service: Optional[GridFSStorageService] = None


def get_gridfs_service() -> GridFSStorageService:
    """Get singleton GridFSStorageService instance."""
    global _gridfs_service
    
    if _gridfs_service is None:
        _gridfs_service = GridFSStorageService()
    
    return _gridfs_service
