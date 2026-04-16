"""
Interview Invitation document model for MongoDB.
Handles candidate access control, token expiry, and max attempts.
"""
from datetime import datetime, timezone
import uuid
from typing import Optional, Literal
from beanie import Document, PydanticObjectId
from pydantic import Field, EmailStr


InvitationStatus = Literal["invited", "accepted", "completed", "revoked", "expired"]


class InterviewInvitation(Document):
    """
    Invitation to an interview.
    Controls access and limits attempts.
    """

    company_id: PydanticObjectId = Field(..., description="Tenant key — ref: companies._id")
    interview_id: PydanticObjectId = Field(..., description="Ref: interviews._id")
    
    # Candidate ref can be null initially if it's an open magic link
    candidate_id: Optional[PydanticObjectId] = Field(None, description="Ref: candidates._id")
    email: EmailStr = Field(..., description="Denormalized candidate email for quick lookup")

    # ─── Access Control ─────────────────────────────────────────
    invitation_token: str = Field(
        default_factory=lambda: str(uuid.uuid4()), 
        description="Unique token for candidate access"
    )
    status: InvitationStatus = Field(default="invited", description="Current status of invitation")
    max_attempts: int = Field(default=1, ge=1, description="How many times candidate can attempt")
    attempts_used: int = Field(default=0, ge=0, description="How many attempts consumed")

    # ─── Timestamps ─────────────────────────────────────────────
    token_expires_at: datetime = Field(..., description="When the link expires")
    invited_by: Optional[PydanticObjectId] = Field(None, description="Admin who sent invite")
    accepted_at: Optional[datetime] = Field(None, description="When candidate first opened link")
    revoked_at: Optional[datetime] = Field(None, description="When admin revoked access")
    revoked_by: Optional[PydanticObjectId] = Field(None, description="Admin who revoked access")

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[PydanticObjectId] = Field(None, description="Admin who deleted")

    class Settings:
        name = "interview_invitations"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "company_id": "507f1f77bcf86cd799439011",
                "interview_id": "507f1f77bcf86cd799439012",
                "email": "candidate@example.com",
                "status": "invited",
                "max_attempts": 1,
                "token_expires_at": "2026-04-01T00:00:00Z"
            }
        }

    def can_attempt(self) -> bool:
        """Check if candidate can start a new attempt."""
        if self.deleted_at is not None:
            return False
        if self.status in ["revoked", "completed", "expired"]:
            return False
        if self.token_expires_at <= datetime.now(timezone.utc):
            return False
        if self.attempts_used >= self.max_attempts:
            return False
        return True

    async def record_attempt(self):
        """Consume one attempt token."""
        self.attempts_used += 1
        self.status = "accepted"
        if not self.accepted_at:
            self.accepted_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
        await self.save()

    async def revoke(self, admin_id: PydanticObjectId):
        """Revoke candidate access."""
        self.status = "revoked"
        self.revoked_at = datetime.now(timezone.utc)
        self.revoked_by = admin_id
        self.updated_at = datetime.now(timezone.utc)
        await self.save()

    async def soft_delete(self, admin_id: Optional[PydanticObjectId] = None):
        """Soft delete the invitation."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = admin_id
        await self.save()
