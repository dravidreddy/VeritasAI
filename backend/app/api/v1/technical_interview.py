"""
HR Interview API routes for candidates.
"""
from typing import Optional
from io import BytesIO
from fastapi import APIRouter, HTTPException, status, Depends, UploadFile, File
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from datetime import datetime

from app.models.interview_attempt import InterviewAttempt
from app.models.candidate import Candidate
from app.models.admin import AdminUser
from app.core.dependencies import get_current_attempt
from app.core.security import verify_magic_link_token
from app.services.interview_service import get_interview_service, InterviewError
from app.services.drive_service import get_drive_service
from app.services.gridfs_service import get_gridfs_service
from app.config import get_settings

router = APIRouter()
settings = get_settings()


# ==================== Response Models ====================

class StartFromRoleRequest(BaseModel):
    token: str
    name: str
    email: str
    phone: Optional[str] = None

class StartFromRoleResponse(BaseModel):
    success: bool
    session_token: str

class QuestionResponse(BaseModel):
    """Question to display to candidate."""
    question_id: str
    question_text: str
    category: str
    is_skippable: bool
    question_number: int
    total_questions: int
    suggested_duration_seconds: int
    options: Optional[list] = None


class ProgressResponse(BaseModel):
    """Interview progress information."""
    current_question: int
    total_questions: int
    percentage: float
    status: str
    time_elapsed_seconds: Optional[int] = None

class McqSubmitRequest(BaseModel):
    selected_option_index: int
    duration_seconds: int = 0

class CodeSubmitRequest(BaseModel):
    code_text: str
    duration_seconds: int = 0

class AnswerSubmitResponse(BaseModel):
    """Response after submitting an answer."""
    success: bool
    answer_id: str
    transcribed_text: str
    confidence: float
    duration_seconds: int
    has_next_question: bool

class UploadUrlResponse(BaseModel):
    """Response containing S3 Presigned URL components."""
    url: str
    fields: dict
    key: str

class AudioReadyRequest(BaseModel):
    """Request indicating audio upload to S3 is complete."""
    s3_key: str
    duration_seconds: int


class SkipResponse(BaseModel):
    """Response after skipping a question."""
    success: bool
    has_next_question: bool


class CompleteResponse(BaseModel):
    """Response after completing interview."""
    success: bool
    interview_id: str
    total_questions_answered: int
    total_questions_skipped: int
    total_duration_seconds: int
    drive_upload_success: bool


# ==================== Interview Endpoints ====================

@router.post("/start-from-role", response_model=StartFromRoleResponse)
async def start_from_role(request: StartFromRoleRequest):
    """Start an interview session statelessly from a signed JWT magic link token."""
    payload = verify_magic_link_token(request.token)
    if not payload or payload.get("module_type") != "technical":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Magic Link token"
        )
        
    admin_id = payload.get("admin_id")
    admin = await AdminUser.get(admin_id)
    if not admin:
        raise HTTPException(status_code=404, detail="Admin not found")
        
    candidate = await Candidate.find_one({
        "email": request.email,
        "company_id": admin.company_id
    })
    if not candidate:
        candidate = Candidate(
            email=request.email,
            name=request.name,
            phone=request.phone,
            metadata={"position": payload.get("role"), "experience_level": payload.get("level")},
            company_id=admin.company_id
        )
        await candidate.insert()
        
    interview_service = get_interview_service()
    
    attempt, session_token = await interview_service.create_interview_attempt(
        candidate_id=candidate.id,
        company_id=admin.company_id,
        role=payload.get("role", "Default Role"),
        experience_level=payload.get("level", "entry"),
        module_type="technical",
        created_by_admin=admin.id
    )
    
    return StartFromRoleResponse(
        success=True,
        session_token=session_token
    )

@router.get("/question", response_model=QuestionResponse)
async def get_current_question(
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """
    Get the current question for the interview.
    
    Returns the next question the candidate should answer.
    """
    interview_service = get_interview_service()
    
    # Check session timeout
    if await interview_service.check_session_timeout(attempt):
        pass
    
    # Get current question
    question = await interview_service.get_current_question(attempt)
    
    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No more questions. Please complete the interview."
        )
    
    return QuestionResponse(
        question_id=str(question.source_question_id),
        question_text=question.question_text,
        category=question.category,
        is_skippable=question.is_skippable,
        question_number=attempt.current_question_index + 1,
        total_questions=10,
        suggested_duration_seconds=question.suggested_duration_seconds,
        options=question.options
    )


@router.get("/progress", response_model=ProgressResponse)
async def get_progress(
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """Get current interview progress."""
    interview_service = get_interview_service()
    progress = await interview_service.get_progress(attempt)
    
    # Calculate elapsed time
    elapsed = None
    if attempt.started_at:
        elapsed = int((datetime.utcnow() - attempt.started_at).total_seconds())
    
    return ProgressResponse(
        **progress,
        time_elapsed_seconds=elapsed
    )


@router.post("/answer/audio")
async def submit_audio_answer():
    """Deprecated V1 Audio Upload Endpoint. Please use S3 Presigned URL + /audio-ready."""
    raise HTTPException(status_code=410, detail="Endpoint deprecated. Use /upload-url and /audio-ready.")


@router.get("/upload-url", response_model=UploadUrlResponse)
async def get_upload_url(
    file_extension: str = "webm",
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """Get a presigned S3/Blob URL for direct client upload for the current question."""
    interview_service = get_interview_service()
    question = await interview_service.get_current_question(attempt)
    if not question:
        raise HTTPException(status_code=400, detail="No current question")
        
    try:
        res = await interview_service.get_presigned_upload_url(
            attempt=attempt, 
            question_id=str(question.source_question_id), 
            file_extension=file_extension
        )
        return UploadUrlResponse(url=res["url"], fields=res["fields"], key=res["key"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate presigned URL: {e}")


@router.post("/audio-ready", response_model=AnswerSubmitResponse)
async def submit_audio_ready(
    request: AudioReadyRequest,
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """Confirm client finished uploading to S3, hook document creation and schedule AI processing."""
    interview_service = get_interview_service()
    question = await interview_service.get_current_question(attempt)
    if not question:
        raise HTTPException(status_code=400, detail="No current question to answer")
        
    try:
        response_id = await interview_service.submit_audio_answer_from_s3(
            attempt=attempt,
            question=question,
            s3_key=request.s3_key,
            duration_seconds=request.duration_seconds
        )
        
        next_question = await interview_service.get_next_question(attempt)
        return AnswerSubmitResponse(
            success=True,
            answer_id=response_id,
            transcribed_text="[Processing Audio...]",
            confidence=0.0,
            duration_seconds=request.duration_seconds,
            has_next_question=next_question is not None
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process ready audio: {e}")


@router.post("/answer/mcq", response_model=AnswerSubmitResponse)
async def submit_mcq_answer(
    request: McqSubmitRequest,
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """Submit an answer for an MCQ question."""
    interview_service = get_interview_service()
    question = await interview_service.get_current_question(attempt)
    
    if not question:
        raise HTTPException(status_code=400, detail="No current question to answer")
        
    try:
        response_id = await interview_service.submit_mcq_answer(
            attempt=attempt,
            question=question,
            selected_option_index=request.selected_option_index,
            duration_seconds=request.duration_seconds
        )
        
        next_question = await interview_service.get_next_question(attempt)
        
        return AnswerSubmitResponse(
            success=True,
            answer_id=response_id,
            transcribed_text="Option Selected",
            confidence=1.0,
            duration_seconds=request.duration_seconds,
            has_next_question=next_question is not None
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process MCQ answer: {str(e)}"
        )

@router.post("/answer/code", response_model=AnswerSubmitResponse)
async def submit_code_answer(
    request: CodeSubmitRequest,
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """Submit a text-based coding answer."""
    interview_service = get_interview_service()
    question = await interview_service.get_current_question(attempt)
    
    if not question:
        raise HTTPException(status_code=400, detail="No current question to answer")
        
    try:
        response_id = await interview_service.submit_code_answer(
            attempt=attempt,
            question=question,
            code_text=request.code_text,
            duration_seconds=request.duration_seconds
        )
        
        next_question = await interview_service.get_next_question(attempt)
        
        return AnswerSubmitResponse(
            success=True,
            answer_id=response_id,
            transcribed_text="Code Submitted",
            confidence=1.0,
            duration_seconds=request.duration_seconds,
            has_next_question=next_question is not None
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process code answer: {str(e)}"
        )


@router.post("/skip", response_model=SkipResponse)
async def skip_question(
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """Skip the current question."""
    interview_service = get_interview_service()
    question = await interview_service.get_current_question(attempt)
    
    if not question:
        raise HTTPException(status_code=400, detail="No current question to skip")
    
    try:
        await interview_service.skip_question(attempt, question)
        next_question = await interview_service.get_next_question(attempt)
        
        return SkipResponse(
            success=True,
            has_next_question=next_question is not None
        )
        
    except InterviewError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/complete", response_model=CompleteResponse)
async def complete_interview(
    attempt: InterviewAttempt = Depends(get_current_attempt)
):
    """
    Complete the interview and queue events.
    """
    interview_service = get_interview_service()
    try:
        export_data = await interview_service.complete_interview(attempt)
        skipped = sum(1 for a in attempt.responses if a.was_skipped)
        
        return CompleteResponse(
            success=True,
            interview_id=str(attempt.id),
            total_questions_answered=len(attempt.responses) - skipped,
            total_questions_skipped=skipped,
            total_duration_seconds=export_data.get("total_duration_seconds", 0),
            drive_upload_success=True
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/export")
async def get_export(attempt: InterviewAttempt = Depends(get_current_attempt)):
    if attempt.status != "completed":
        raise HTTPException(status_code=400, detail="Not completed")
    return {"status": "completed"}


@router.get("/audio/{audio_id}")
async def get_audio_file():
    raise HTTPException(status_code=410, detail="Deprecated. S3 URLs are directly accessible by clients.")

@router.get("/audio")
async def list_session_audio():
    raise HTTPException(status_code=410, detail="Deprecated.")

