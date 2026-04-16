"""
Security utilities for token generation, hashing, and authentication.
"""
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Tuple
from jose import jwt, JWTError
import logging

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# JWT Configuration
ALGORITHM = "HS256"


def create_magic_link_token(
    role: str,
    experience_level: str,
    module_type: str,
    question_ids: list[str],
    created_by_admin: str,
    expires_delta: Optional[timedelta] = None
) -> str:
    """Create a stateless JWT magic link token for candidate interviews."""
    if expires_delta is None:
        expires_delta = timedelta(days=7) # Magic links typically last longer
    
    expire = datetime.utcnow() + expires_delta
    
    to_encode = {
        "role": role,
        "level": experience_level,
        "module_type": module_type,
        "q": question_ids,
        "admin_id": created_by_admin,
        "exp": expire,
        "type": "magic_link"
    }
    
    return jwt.encode(to_encode, settings.secret_key, algorithm=ALGORITHM)


def verify_magic_link_token(token: str) -> Optional[dict]:
    """Verify and decode a stateless magic link JWT."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM]
        )
        
        if payload.get("type") != "magic_link":
            return None
            
        return payload
        
    except JWTError as e:
        logger.warning(f"Magic link token verification failed: {e}")
        return None


def hash_token(token: str) -> str:
    """Hash a token for secure storage."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_interview_token(
    candidate_id: str,
    session_id: str,
    expires_delta: Optional[timedelta] = None
) -> str:
    """Create a JWT token for interview session."""
    if expires_delta is None:
        expires_delta = timedelta(hours=settings.magic_link_expiry_hours)
    
    expire = datetime.utcnow() + expires_delta
    
    to_encode = {
        "sub": candidate_id,
        "session_id": session_id,
        "exp": expire,
        "type": "interview"
    }
    
    return jwt.encode(to_encode, settings.secret_key, algorithm=ALGORITHM)


def verify_interview_token(token: str) -> Optional[dict]:
    """Verify and decode an interview token."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM]
        )
        
        if payload.get("type") != "interview":
            return None
            
        return payload
        
    except JWTError as e:
        logger.warning(f"Token verification failed: {e}")
        return None


def create_admin_token(admin_id: str, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT token for admin access."""
    if expires_delta is None:
        expires_delta = timedelta(hours=24)
    
    expire = datetime.utcnow() + expires_delta
    
    to_encode = {
        "sub": admin_id,
        "exp": expire,
        "type": "admin"
    }
    
    return jwt.encode(to_encode, settings.secret_key, algorithm=ALGORITHM)


def verify_admin_token(token: str) -> Optional[dict]:
    """Verify and decode an admin token."""
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM]
        )
        
        if payload.get("type") != "admin":
            return None
            
        return payload
        
    except JWTError as e:
        logger.warning(f"Admin token verification failed: {e}")
        return None


def generate_session_id() -> str:
    """Generate a unique session identifier."""
    return secrets.token_hex(16)


def calculate_token_expiry() -> datetime:
    """Calculate token expiry datetime."""
    return datetime.utcnow() + timedelta(hours=settings.magic_link_expiry_hours)
