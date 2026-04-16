"""
Company document model for MongoDB.
Represents a tenant in the multi-tenant system.
"""
from datetime import datetime, timezone
from typing import Optional
from beanie import Document
from pydantic import BaseModel, Field


class CompanyLimits(BaseModel):
    """Subscription limits for a company."""
    max_admins: int = Field(default=10, description="Maximum number of admin users")
    max_interviews_per_month: int = Field(default=100, description="Monthly interview limit")
    max_candidates_per_interview: int = Field(default=500, description="Candidates per interview")
    ai_evaluations_enabled: bool = Field(default=True, description="Whether AI eval is enabled")


class CompanyAnalytics(BaseModel):
    """Denormalized analytics across the entire company."""
    total_interviews: int = Field(default=0, description="Total interviews created")
    active_interviews: int = Field(default=0, description="Currently active interviews")
    total_candidates: int = Field(default=0, description="Total candidates in talent pool")
    total_attempts: int = Field(default=0, description="Total interview attempts made")


class Company(Document):
    """Company / tenant document. Root of all multi-tenant scoping."""

    # ─── Identity ───────────────────────────────────────────────
    name: str = Field(..., min_length=1, max_length=200, description="Company display name")
    slug: str = Field(..., min_length=1, max_length=100, description="URL-safe unique slug")
    domain: Optional[str] = Field(None, max_length=253, description="Company email domain for SSO")
    logo_url: Optional[str] = Field(None, description="URL to company logo")

    # ─── Subscription & Limits ──────────────────────────────────
    plan: str = Field(
        default="free",
        description="Subscription plan: free | pro | enterprise"
    )
    limits: CompanyLimits = Field(default_factory=CompanyLimits)

    # ─── Status ─────────────────────────────────────────────────
    is_active: bool = Field(default=True, description="Whether the company account is active")

    # ─── Timestamps ─────────────────────────────────────────────
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # ─── Analytics (denormalized) ───────────────────────────────
    analytics: CompanyAnalytics = Field(default_factory=CompanyAnalytics)

    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[str] = Field(None, description="Admin email or ID who deleted")

    class Settings:
        name = "companies"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "name": "PineStack Solutions",
                "slug": "pinestack-solutions",
                "domain": "pinestack.com",
                "plan": "pro",
                "limits": {
                    "max_admins": 10,
                    "max_interviews_per_month": 100,
                    "max_candidates_per_interview": 500,
                    "ai_evaluations_enabled": True
                },
                "is_active": True
            }
        }

    async def touch(self):
        """Update the updated_at timestamp."""
        self.updated_at = datetime.now(timezone.utc)
        await self.save()

    async def soft_delete(self, admin_identifier: Optional[str] = None):
        """Soft delete the company."""
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = admin_identifier
        self.is_active = False
        await self.save()
