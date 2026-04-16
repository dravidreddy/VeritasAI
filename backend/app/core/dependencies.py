"""
FastAPI dependencies for authentication and database access.
"""
from typing import Optional
from fastapi import Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.security import verify_interview_token, verify_admin_token
from app.models.interview_attempt import InterviewAttempt
from app.models.candidate import Candidate

security = HTTPBearer(auto_error=False)


async def get_current_attempt(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> InterviewAttempt:
    """Get current interview attempt from token."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token"
        )
    
    token = credentials.credentials
    payload = verify_interview_token(token)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )
    
    # We still read the key "session_id" from JWT for backward client compat
    attempt_id = payload.get("session_id") or payload.get("attempt_id")
    attempt = await InterviewAttempt.get(attempt_id)
    
    if not attempt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interview attempt not found"
        )
    
    if attempt.status == "expired" or attempt.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Interview session has expired"
        )
    
    if attempt.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Interview session already completed"
        )
    
    return attempt


async def get_admin_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> dict:
    """Verify admin access."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing admin token"
        )
    
    token = credentials.credentials
    payload = verify_admin_token(token)
    
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin credentials"
        )
    
    return payload


async def get_attempt_by_token(token: str) -> Optional[InterviewAttempt]:
    """Get attempt by magic link token."""
    attempt = await InterviewAttempt.get_by_token(token)
    return attempt
