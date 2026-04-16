"""
Interview document model for MongoDB.
Represents an interview TEMPLATE with snapshotted questions.
This is NOT the candidate's attempt — see interview_attempt.py for that.
"""
from datetime import datetime, timezone
from typing import Optional, List, Literal
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field


FlowType = Literal["fixed", "adaptive"]


class QuestionSnapshot(BaseModel):
    """
    Immutable copy of a question, frozen at interview creation time.
    Changes to the source question in question_bank will NOT affect this snapshot.
    """
    source_question_id: PydanticObjectId = Field(..., description="Lineage ref to question_bank._id")
    snapshot_version: int = Field(..., ge=1, description="Version of question when snapshotted")
    question_text: str = Field(..., description="Frozen question text")
    category: str = Field(..., description="Question category")
    options: Optional[List[dict]] = Field(None, description="MCQ options if applicable")
    ideal_answer: Optional[str] = Field(None, description="Frozen ideal answer for AI grading")
    evaluation_hints: Optional[str] = Field(None, description="Frozen hints for AI evaluator")
    max_score: int = Field(default=10, description="Maximum score")
    suggested_duration_seconds: int = Field(default=120, description="Suggested answer time")
    is_skippable: bool = Field(default=True, description="Whether candidate can skip")
    order_index: int = Field(..., ge=0, description="Order within the module")


class InterviewModule(BaseModel):
    """
    A module (round) within an interview — e.g., HR Screening or Technical Assessment.
    Contains snapshotted questions.
    """
    module_type: str = Field(..., description="hr | technical")
    title: str = Field(..., min_length=1, description="Display title for this module")
    order: int = Field(..., ge=0, description="Module execution order")
    duration_limit_minutes: Optional[int] = Field(None, ge=1, description="Time limit for this module")
    questions: List[QuestionSnapshot] = Field(..., min_length=1, description="Snapshotted questions")


class InterviewStats(BaseModel):
    """Denormalized stats updated via $inc on attempt completion."""
    total_attempts: int = Field(default=0)
    completed_attempts: int = Field(default=0)
    abandoned_attempts: int = Field(default=0)
    total_invited: int = Field(default=0)
    average_score: Optional[float] = Field(None, description="Running average percentage score")
    highest_score: Optional[float] = Field(None, description="Highest percentage score so far")
    lowest_score: Optional[float] = Field(None, description="Lowest percentage score so far")
    last_reconciled_at: Optional[datetime] = Field(None, description="When stats were last background-reconciled")


class Interview(Document):
    """
    Interview template — defines what questions to ask, for which role,
    with what configuration. Candidates take ATTEMPTS against this template.

    Questions are SNAPSHOTTED at creation time. Edits to question_bank
    do NOT affect existing interviews.
    """

    company_id: PydanticObjectId = Field(..., description="Tenant key — ref: companies._id")

    # ─── Versioning ─────────────────────────────────────────────
    version: int = Field(default=1, ge=1, description="Template version")
    parent_interview_id: Optional[PydanticObjectId] = Field(None, description="Ref to previous version if edited")
    is_draft: bool = Field(default=True, description="Draft interviews can be edited")
    published_at: Optional[datetime] = Field(None, description="When interview was locked/published")

    # ─── Interview Identity ─────────────────────────────────────
    title: str = Field(..., min_length=1, max_length=300, description="Interview title")
    description: Optional[str] = Field(None, max_length=2000, description="Interview description")
    role: str = Field(..., min_length=1, max_length=100, description="Target job role")
    experience_level: str = Field(..., description="entry | junior | mid | senior | lead")

    # ─── Modules (embedded, with snapshotted questions) ─────────
    modules: List[InterviewModule] = Field(..., min_length=1, description="Interview modules/rounds")

    # ─── Access Links ───────────────────────────────────────────
    magic_link_token: str = Field(..., description="Unique shareable magic link token")
    magic_link_expires_at: datetime = Field(..., description="Token expiry time")

    # ─── Configuration ──────────────────────────────────────────
    flow_type: FlowType = Field(default="fixed", description="fixed | adaptive")
    max_attempts_per_candidate: int = Field(default=1, ge=1, description="Max attempts per candidate")
    is_active: bool = Field(default=True, description="Whether interview is accepting attempts")
    allow_camera: bool = Field(default=True, description="Whether camera is required")
    allow_screen_share: bool = Field(default=False, description="Whether screen sharing is enabled")

    # ─── Scheduling ─────────────────────────────────────────────
    available_from: Optional[datetime] = Field(None, description="Interview window start")
    available_until: Optional[datetime] = Field(None, description="Interview window end")

    # ─── Stats (denormalized) ───────────────────────────────────
    stats: InterviewStats = Field(default_factory=InterviewStats)

    # ─── Metadata ───────────────────────────────────────────────
    created_by: PydanticObjectId = Field(..., description="Admin who created this interview")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[PydanticObjectId] = Field(None, description="Admin who deleted this interview")

    class Settings:
        name = "interviews"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "company_id": "507f1f77bcf86cd799439011",
                "title": "Backend Engineer - Mid Level",
                "role": "Backend Engineer",
                "experience_level": "mid",
                "flow_type": "fixed",
                "max_attempts_per_candidate": 1,
                "is_active": True
            }
        }

    def get_total_questions(self) -> int:
        """Get total question count across all modules."""
        return sum(len(m.questions) for m in self.modules)

    def get_module(self, index: int) -> Optional[InterviewModule]:
        """Get a module by index, safely."""
        if 0 <= index < len(self.modules):
            return self.modules[index]
        return None

    @classmethod
    async def get_by_magic_link(cls, token: str) -> Optional["Interview"]:
        """Find an interview by its magic link token."""
        return await cls.find_one({"magic_link_token": token, "is_active": True, "deleted_at": None})

    @classmethod
    async def get_active_for_company(
        cls, company_id: PydanticObjectId
    ) -> List["Interview"]:
        """Get all active interviews for a company, newest first."""
        return await cls.find(
            {"company_id": company_id, "is_active": True, "deleted_at": None}
        ).sort("-created_at").to_list()

    async def soft_delete(self, admin_id: Optional[PydanticObjectId] = None):
        """Soft delete the interview."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = admin_id
        self.is_active = False
        self.magic_link_token = f"deleted_{self.magic_link_token}_{datetime.now().timestamp()}" # invalidate
        await self.save()
