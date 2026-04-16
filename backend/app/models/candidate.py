"""
Candidate document model for MongoDB.
Scoped to a company for multi-tenant isolation.
"""
from datetime import datetime, timezone
from typing import Optional, Literal
from beanie import Document, PydanticObjectId
from pydantic import EmailStr, Field


CandidateStatus = Literal["active", "blacklisted", "hired"]
CandidateSource = Literal["linkedin", "referral", "careers_page", "other"]


class Candidate(Document):
    """Candidate profile — always belongs to exactly one company."""

    company_id: PydanticObjectId = Field(..., description="Tenant key — ref: companies._id")

    # ─── Identity ───────────────────────────────────────────────
    email: EmailStr = Field(..., description="Candidate email (unique per company)")
    name: str = Field(..., min_length=1, max_length=100, description="Full name")
    phone: Optional[str] = Field(None, max_length=20, description="Phone number")

    # ─── Professional Info ──────────────────────────────────────
    current_role: Optional[str] = Field(None, max_length=100, description="Current job title")
    years_of_experience: Optional[int] = Field(None, ge=0, description="Years of experience")
    resume_url: Optional[str] = Field(None, description="S3/Blob URL to resume PDF")

    # ─── Source Tracking ────────────────────────────────────────
    source: Optional[CandidateSource] = Field(None, description="How the candidate was sourced")
    referred_by: Optional[str] = Field(None, max_length=100, description="Referrer name")

    # ─── Status ─────────────────────────────────────────────────
    status: CandidateStatus = Field(default="active", description="Candidate status")

    # ─── Timestamps ─────────────────────────────────────────────
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: Optional[PydanticObjectId] = Field(None, description="Admin who created this candidate")

    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[PydanticObjectId] = Field(None, description="Admin who deleted this candidate")

    class Settings:
        name = "candidates"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "company_id": "507f1f77bcf86cd799439011",
                "email": "john.doe@example.com",
                "name": "John Doe",
                "phone": "+1234567890",
                "current_role": "Junior Developer",
                "years_of_experience": 2,
                "source": "linkedin",
                "status": "active"
            }
        }

    async def touch(self):
        """Update the updated_at timestamp."""
        self.updated_at = datetime.now(timezone.utc)
        await self.save()

    async def soft_delete(self, admin_id: Optional[PydanticObjectId] = None):
        """Soft delete the candidate."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = admin_id
        await self.save()
