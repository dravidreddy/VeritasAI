"""
Authentication API routes.
"""
from fastapi import APIRouter, HTTPException, status, Request
from pydantic import BaseModel, EmailStr
from datetime import datetime

from app.models.interview_attempt import InterviewAttempt
from app.core.security import create_interview_token
from app.config import get_settings

router = APIRouter()
settings = get_settings()


class StartInterviewRequest(BaseModel):
    """Request to start interview with magic link token."""
    token: str


class StartInterviewResponse(BaseModel):
    """Response after validating magic link."""
    access_token: str
    token_type: str = "bearer"
    session_id: str
    candidate_name: str
    module_type: str
    total_questions: int


@router.post("/start/{token}", response_model=StartInterviewResponse)
async def start_interview_with_token(
    token: str,
    request: Request
):
    """
    Validate magic link token and start interview session.
    
    This endpoint is called when candidate clicks the magic link.
    """
    # Find attempt by token
    attempt = await InterviewAttempt.get_by_token(token)
    
    if not attempt or attempt.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid or expired interview link"
        )
    
    # Check token expiry
    if not attempt.is_token_valid():
        await attempt.mark_expired()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Interview link has expired. Please contact HR for a new link."
        )
    
    # Check attempt status
    if attempt.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This interview has already been completed."
        )
    
    if attempt.status == "expired":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This interview session has expired."
        )
    
    # Get candidate info
    from app.models.candidate import Candidate
    candidate = await Candidate.get(attempt.candidate_id)
    
    if not candidate:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidate not found"
        )
    
    # Update session
    browser_info = request.headers.get("user-agent", "unknown")
    client_ip = request.client.host if request.client else "unknown"
    
    # Check if resuming or starting fresh
    from app.services.interview_service import get_interview_service
    interview_service = get_interview_service()
    
    attempt = await interview_service.start_session(
        attempt=attempt,
        browser_info=browser_info,
        ip_address=client_ip[:20]  # Mask/truncate IP
    )
    
    # Generate JWT for subsequent requests
    access_token = create_interview_token(
        candidate_id=str(candidate.id),
        session_id=str(attempt.id)
    )
    
    # Needs a way to know module_type, which was in InterviewSession but in InterviewAttempt it's inside the parent Interview document or not.
    # For now, we will return 'hr' explicitly since this is hr_auth.
    return StartInterviewResponse(
        access_token=access_token,
        session_id=str(attempt.id),
        candidate_name=candidate.name,
        module_type="hr",
        total_questions=10  # Legacy placeholder, actual length is dynamically resolved later
    )


class TokenValidateRequest(BaseModel):
    """Request to validate a token."""
    token: str


@router.post("/validate")
async def validate_token(request: TokenValidateRequest):
    """Check if a magic link token is still valid."""
    attempt = await InterviewAttempt.get_by_token(request.token)
    
    if not attempt or attempt.deleted_at is not None:
        return {"valid": False, "reason": "not_found"}
    
    if not attempt.is_token_valid():
        return {"valid": False, "reason": "expired"}
    
    if attempt.status == "completed":
        return {"valid": False, "reason": "completed"}
    
    if attempt.status == "expired":
        return {"valid": False, "reason": "session_expired"}
    
    return {
        "valid": True,
        "status": attempt.status,
        "module_type": "hr"
    }
