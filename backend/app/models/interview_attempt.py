"""
Interview Attempt document model for MongoDB.
Replaces the old interview_sessions, answers, and audio_files collections.
Responses are embedded for single-query access.
"""
from datetime import datetime, timezone
import uuid
from typing import Optional, List, Literal
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field

AttemptStatus = Literal["pending", "active", "paused", "completed", "expired", "abandoned"]
MAX_RESPONSES_PER_ATTEMPT = 100


class AIEvaluation(BaseModel):
    """AI evaluation result for a single response."""
    score: float = Field(..., ge=0, le=10, description="AI score (0-10)")
    max_score: float = Field(default=10, description="Maximum possible score")
    feedback: str = Field(..., description="AI-generated feedback")
    strengths: List[str] = Field(default_factory=list, description="Identified strengths")
    weaknesses: List[str] = Field(default_factory=list, description="Identified weaknesses")
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    model_used: str = Field(..., description="LLM model used for evaluation")
    evaluation_version: str = Field(default="v1", description="Evaluation pipeline version")


class AdaptiveMetadata(BaseModel):
    """Metadata for adaptive/follow-up questions."""
    triggered_by_response_index: int = Field(..., ge=0)
    ai_model_used: str = Field(...)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Response(BaseModel):
    """
    A single candidate response to a question.
    Embedded inside InterviewAttempt.responses[].
    """
    response_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Idempotency key")
    module_index: int = Field(..., ge=0, description="Which module this response belongs to")
    question_index: int = Field(..., ge=0, description="Which question within the module")
    source_question_id: PydanticObjectId = Field(..., description="Lineage ref for analytics")
    
    # ─── Flow Control ───────────────────────────────────────────
    is_adaptive: bool = Field(default=False, description="Is this a follow-up question?")
    adaptive_metadata: Optional[AdaptiveMetadata] = Field(None)

    # ─── Answer Content ─────────────────────────────────────────
    transcription: Optional[str] = Field(None, description="Transcribed text from audio")
    audio_url: Optional[str] = Field(None, description="S3/Azure Blob URL to audio recording")
    text_answer: Optional[str] = Field(None, description="Text answer for coding/text questions")
    selected_option_index: Optional[int] = Field(None, description="Selected MCQ option index")

    # ─── Audio Metadata ─────────────────────────────────────────
    audio_duration_seconds: Optional[float] = Field(None, ge=0, description="Audio duration")
    audio_file_size_bytes: Optional[int] = Field(None, ge=0, description="Audio file size")
    transcription_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Whisper confidence")
    transcription_language: Optional[str] = Field(None, description="Detected language")

    # ─── AI Evaluation ──────────────────────────────────────────
    ai_evaluation: Optional[AIEvaluation] = Field(None, description="Populated async by worker")

    # ─── Timing ─────────────────────────────────────────────────
    started_at: Optional[datetime] = Field(None, description="When question was presented")
    answered_at: Optional[datetime] = Field(None, description="When answer was submitted")
    duration_seconds: int = Field(default=0, ge=0, description="Time taken to answer")

    # ─── AI Embeddings ──────────────────────────────────────────
    answer_embedding: Optional[List[float]] = Field(None, description="Vector embedding of transcription")
    embedding_model: Optional[str] = Field(None, description="Model used for embedding")

    # ─── Flags ──────────────────────────────────────────────────
    was_skipped: bool = Field(default=False, description="Whether candidate skipped this question")


class OverallEvaluation(BaseModel):
    """Aggregate AI evaluation computed after all responses are graded."""
    total_score: float = Field(..., ge=0, description="Sum of all response scores")
    max_possible_score: float = Field(..., ge=0, description="Sum of all max_scores")
    percentage: float = Field(..., ge=0, le=100, description="Score as percentage")
    grade: str = Field(..., description="Letter grade or band: A+ | A | B | C | D | F")
    summary: str = Field(..., description="AI-generated overall summary")
    recommendation: str = Field(
        ...,
        description="strong_hire | proceed_to_next_round | borderline | reject"
    )
    key_strengths: List[str] = Field(default_factory=list)
    key_weaknesses: List[str] = Field(default_factory=list)
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    model_used: str = Field(..., description="LLM model used")
    semantic_similarity_score: Optional[float] = Field(None, description="Aggregated embedding similarity score")


class BehavioralEvent(BaseModel):
    """A tracked event for anti-cheat and session analysis."""
    event_type: str = Field(..., description="tab_switch | window_blur | copy_paste | connection_drop")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_seconds: Optional[float] = Field(None)
    metadata: Optional[dict] = Field(None)


class BehavioralTracking(BaseModel):
    """Container for anti-cheat tracking data."""
    events: List[BehavioralEvent] = Field(default_factory=list)
    tab_switch_count: int = Field(default=0)
    total_blur_seconds: float = Field(default=0.0)
    copy_paste_count: int = Field(default=0)
    suspicion_score: Optional[float] = Field(None)
    flagged_for_review: bool = Field(default=False)


class RateLimitContext(BaseModel):
    """Context for abuse protection."""
    strike_count: int = Field(default=0, ge=0)
    last_strike_at: Optional[datetime] = Field(None)
    is_locked: bool = Field(default=False)
    locked_until: Optional[datetime] = Field(None)
    lock_reason: Optional[str] = Field(None)


class InterviewAttempt(Document):
    """
    A candidate's actual interview session.
    Contains all responses, AI evaluations, and session metadata.

    Replaces: interview_sessions + answers + audio_files (3 collections → 1)
    """

    company_id: PydanticObjectId = Field(..., description="Tenant key — ref: companies._id")
    interview_id: PydanticObjectId = Field(..., description="Ref: interviews._id")
    candidate_id: PydanticObjectId = Field(..., description="Ref: candidates._id")
    invitation_id: Optional[PydanticObjectId] = Field(None, description="Ref: interview_invitations._id")
    attempt_number: int = Field(default=1, ge=1, description="Which attempt this is for the candidate")
    interview_version: int = Field(default=1, ge=1, description="Version of the interview template taken")

    # ─── Session Identity ──────────────────────────────────────
    auth_token: str = Field(..., description="Magic link token for candidate auth")
    token_expires_at: datetime = Field(..., description="Token expiry time")

    # ─── Status ─────────────────────────────────────────────────
    status: AttemptStatus = Field(default="pending", description="Current attempt status")

    # ─── Progress ───────────────────────────────────────────────
    current_module_index: int = Field(default=0, ge=0, description="Active module index")
    current_question_index: int = Field(default=0, ge=0, description="Active question within module")

    # ─── Timing ─────────────────────────────────────────────────
    started_at: Optional[datetime] = Field(None, description="When candidate began")
    last_activity_at: Optional[datetime] = Field(None, description="Last interaction timestamp")
    completed_at: Optional[datetime] = Field(None, description="When attempt completed")
    total_duration_seconds: int = Field(default=0, ge=0, description="Total duration")

    # ─── Responses (EMBEDDED) ──────────────────────────────────
    responses: List[Response] = Field(default_factory=list, description="All candidate responses")
    estimated_doc_size_bytes: int = Field(default=0, description="Approximate BSON document size")

    # ─── Overall AI Evaluation ──────────────────────────────────
    overall_evaluation: Optional[OverallEvaluation] = Field(
        None, description="Aggregate evaluation — populated after all responses graded"
    )

    # ─── Session Metadata ───────────────────────────────────────
    browser_info: Optional[str] = Field(None, description="Browser/client user agent")
    ip_address: Optional[str] = Field(None, description="Client IP (should be masked)")
    
    # ─── Hardening Fields ───────────────────────────────────────
    behavioral_tracking: BehavioralTracking = Field(default_factory=BehavioralTracking)
    rate_limit_context: RateLimitContext = Field(default_factory=RateLimitContext)

    # ─── Timestamps ─────────────────────────────────────────────
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    
    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[PydanticObjectId] = Field(None, description="Admin who deleted this attempt")

    class Settings:
        name = "interview_attempts"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "company_id": "507f1f77bcf86cd799439011",
                "interview_id": "507f1f77bcf86cd799439012",
                "candidate_id": "507f1f77bcf86cd799439013",
                "auth_token": "a1b2c3d4-e5f6-7890",
                "status": "active",
                "current_module_index": 0,
                "current_question_index": 3
            }
        }

    def is_token_valid(self) -> bool:
        """Check if the session token is still valid."""
        return datetime.now(timezone.utc) < self.token_expires_at

    def can_resume(self, timeout_minutes: int = 3) -> bool:
        """Check if session can be resumed (within timeout)."""
        if self.deleted_at is not None:
            return False
        if self.rate_limit_context.is_locked:
            unlocked = self.rate_limit_context.locked_until and datetime.now(timezone.utc) > self.rate_limit_context.locked_until
            if not unlocked:
                return False
        if not self.last_activity_at:
            return True
        elapsed = (datetime.now(timezone.utc) - self.last_activity_at).total_seconds()
        return elapsed < (timeout_minutes * 60)

    def validate_response_limit(self) -> bool:
        """Ensure the document does not grow beyond the hard limit."""
        return len(self.responses) < MAX_RESPONSES_PER_ATTEMPT

    async def update_activity(self):
        """Update last activity timestamp."""
        self.last_activity_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        await self.save()

    async def mark_completed(self):
        """Mark attempt as completed and calculate duration."""
        self.status = "completed"
        self.completed_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        if self.started_at:
            self.total_duration_seconds = int(
                (self.completed_at - self.started_at).total_seconds()
            )
        await self.save()

    async def mark_expired(self):
        """Mark attempt as expired."""
        self.status = "expired"
        self.updated_at = datetime.now(timezone.utc)
        await self.save()

    async def soft_delete(self, admin_id: Optional[PydanticObjectId] = None):
        """Soft delete the attempt."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = admin_id
        await self.save()

    @classmethod
    async def get_by_token(cls, token: str) -> Optional["InterviewAttempt"]:
        """Find an attempt by its auth token."""
        return await cls.find_one({"auth_token": token})

    @classmethod
    async def get_for_interview(
        cls, company_id: PydanticObjectId, interview_id: PydanticObjectId
    ) -> List["InterviewAttempt"]:
        """Get all attempts for an interview (tenant-scoped)."""
        return await cls.find(
            {"company_id": company_id, "interview_id": interview_id, "deleted_at": None}
        ).sort("-created_at").to_list()

    @classmethod
    async def count_by_status(
        cls,
        company_id: PydanticObjectId,
        interview_id: PydanticObjectId,
        status: AttemptStatus,
    ) -> int:
        """Count attempts by status for an interview."""
        return await cls.find(
            {
                "company_id": company_id,
                "interview_id": interview_id,
                "status": status,
                "deleted_at": None,
            }
        ).count()
