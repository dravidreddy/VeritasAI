"""
Question Bank document model for MongoDB.
Unified, tenant-scoped question storage.
Replaces the old questions, level_questions, and role_link question arrays.
"""
from datetime import datetime, timezone
from typing import Optional, List, Literal
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field


QuestionType = Literal["hr", "technical"]
HRCategory = Literal[
    "introduction", "experience", "behavioral", "situational",
    "strengths_weaknesses", "compensation", "availability"
]
TechnicalCategory = Literal[
    "mcq", "scenario", "coding", "system_design", "theoretical"
]
QuestionCategory = Literal[
    # HR
    "introduction", "experience", "behavioral", "situational",
    "strengths_weaknesses", "compensation", "availability",
    # Technical
    "mcq", "scenario", "coding", "system_design", "theoretical"
]
ExperienceLevel = Literal["entry", "junior", "mid", "senior", "lead"]
Difficulty = Literal["easy", "medium", "hard"]

# Sentinel company_id for platform-wide shared questions
SYSTEM_COMPANY_ID = PydanticObjectId("000000000000000000000000")


class MCQOption(BaseModel):
    """A single MCQ option."""
    text: str = Field(..., min_length=1, description="Option text")
    is_correct: bool = Field(default=False, description="Whether this is the correct answer")


class QuestionBank(Document):
    """
    Centralized question bank entry.

    Questions with company_id = SYSTEM_COMPANY_ID are platform defaults
    available to ALL companies. Company-specific questions use the
    company's own ObjectId.
    """

    company_id: PydanticObjectId = Field(..., description="Tenant key — ref: companies._id")

    # ─── Classification ─────────────────────────────────────────
    type: QuestionType = Field(..., description="hr | technical")
    category: QuestionCategory = Field(..., description="Question category within type")

    # ─── Targeting ──────────────────────────────────────────────
    role: str = Field(..., min_length=1, max_length=100, description="Target job role")
    experience_level: ExperienceLevel = Field(..., description="Target experience level")
    difficulty: Difficulty = Field(default="medium", description="Question difficulty")
    tags: List[str] = Field(default_factory=list, description="Searchable tags")

    # ─── Content ────────────────────────────────────────────────
    question_text: str = Field(..., min_length=10, description="The question to ask")
    options: Optional[List[MCQOption]] = Field(None, description="MCQ options (only for mcq category)")

    # ─── Evaluation Context ─────────────────────────────────────
    ideal_answer: Optional[str] = Field(None, description="Ideal answer for AI grading context")
    evaluation_hints: Optional[str] = Field(None, description="Hints for AI evaluator")
    max_score: int = Field(default=10, ge=1, description="Maximum score for this question")
    
    # ─── AI Embeddings ──────────────────────────────────────────
    ideal_answer_embedding: Optional[List[float]] = Field(None, description="Vector embedding of ideal answer")
    embedding_model: Optional[str] = Field(None, description="Model used to generate embedding")

    # ─── Configuration ──────────────────────────────────────────
    suggested_duration_seconds: int = Field(default=120, ge=10, description="Suggested answer time")
    is_skippable: bool = Field(default=True, description="Whether candidate can skip")
    is_active: bool = Field(default=True, description="Whether question is usable")
    version: int = Field(default=1, ge=1, description="Question version — increments on edit")

    # ─── Timestamps ─────────────────────────────────────────────
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: Optional[PydanticObjectId] = Field(None, description="Admin who created this")

    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[PydanticObjectId] = Field(None, description="Admin who deleted this question")

    class Settings:
        name = "question_bank"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "company_id": "000000000000000000000000",
                "type": "technical",
                "category": "scenario",
                "role": "Backend Engineer",
                "experience_level": "mid",
                "difficulty": "medium",
                "tags": ["python", "fastapi", "async"],
                "question_text": "Design a rate limiter for an API gateway. Explain your approach.",
                "ideal_answer": "A rate limiter should use a sliding window algorithm...",
                "max_score": 10,
                "suggested_duration_seconds": 180,
                "is_skippable": True,
                "is_active": True,
                "version": 1
            }
        }

    @classmethod
    async def get_for_role(
        cls,
        company_id: PydanticObjectId,
        q_type: QuestionType,
        role: str,
        experience_level: ExperienceLevel,
    ) -> List["QuestionBank"]:
        """
        Get active questions for a role, including system-wide defaults.
        Company-specific questions and platform defaults are both returned.
        """
        return await cls.find(
            {
                "company_id": {"$in": [company_id, SYSTEM_COMPANY_ID]},
                "type": q_type,
                "role": role,
                "experience_level": experience_level,
                "is_active": True,
            }
        ).sort("category", "difficulty").to_list()

    @classmethod
    async def count_for_role(
        cls,
        company_id: PydanticObjectId,
        q_type: QuestionType,
        role: str,
        experience_level: ExperienceLevel,
    ) -> int:
        """Count active questions available for a role."""
        return await cls.find(
            {
                "company_id": {"$in": [company_id, SYSTEM_COMPANY_ID]},
                "type": q_type,
                "role": role,
                "experience_level": experience_level,
                "is_active": True,
                "deleted_at": None,
            }
        ).count()

    def to_snapshot(self, order_index: int) -> dict:
        """
        Create an immutable snapshot dict for embedding in an interview.
        This is the critical method that ensures past interviews are never
        affected by future edits to this question.
        """
        snapshot = {
            "source_question_id": self.id,
            "snapshot_version": self.version,
            "question_text": self.question_text,
            "category": self.category,
            "options": [opt.model_dump() for opt in self.options] if self.options else None,
            "ideal_answer": self.ideal_answer,
            "evaluation_hints": self.evaluation_hints,
            "max_score": self.max_score,
            "suggested_duration_seconds": self.suggested_duration_seconds,
            "is_skippable": self.is_skippable,
            "order_index": order_index,
        }
        return snapshot

    async def soft_delete(self, admin_id: Optional[PydanticObjectId] = None):
        """Soft delete the question."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = admin_id
        self.is_active = False
        await self.save()
