"""
Application configuration using Pydantic Settings.
Loads environment variables from .env file.
"""
from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings
from pydantic import Field
import json


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # App Settings
    app_name: str = "AI Interview System"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = Field(..., min_length=32)
    
    # MongoDB
    mongodb_uri: str = Field(..., description="MongoDB Atlas connection string")
    mongodb_database: str = "ai_interview_system"
    
    # Redis Queue
    redis_url: str = "redis://localhost:6379/0"
    
    # RabbitMQ Event Bus
    rabbitmq_url: str = "amqp://guest:guest@localhost/"
    
    # Magic Link
    magic_link_expiry_hours: int = 24
    frontend_url: str = "http://localhost:3000"
    
    # Email
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "noreply@pinestack.com"
    
    # Audio
    audio_storage_path: str = "./audio_storage"
    max_audio_size_mb: int = 50
    
    # Whisper
    whisper_model: str = "base"
    
    # Google Drive
    google_drive_folder_id: str = ""
    google_credentials_path: str = "./credentials/google_service_account.json"
    
    # Groq
    groq_api_key: str = ""
    
    # Session
    session_timeout_minutes: int = 3
    interview_max_duration_minutes: int = 30
    
    # S3 Storage
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region_name: str = "us-east-1"
    s3_bucket_name: str = "pinestack-interviews"
    
    # CORS
    cors_origins: str = '["http://localhost:3000", "http://localhost:8000"]'
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins from JSON string."""
        return json.loads(self.cors_origins)
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
