"""
Admin user document model for MongoDB.
Scoped to a company for multi-tenant isolation.
"""
from datetime import datetime, timezone
from typing import Optional
from beanie import Document, PydanticObjectId
from pydantic import EmailStr, Field
from passlib.context import CryptContext

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AdminUser(Document):
    """Admin user — always belongs to exactly one company."""

    company_id: PydanticObjectId = Field(..., description="Tenant key — ref: companies._id")

    # ─── Identity ───────────────────────────────────────────────
    email: EmailStr = Field(..., description="Admin email (unique per company)")
    hashed_password: str = Field(..., description="Bcrypt hashed password")
    name: str = Field(..., min_length=1, max_length=100, description="Full name")

    # ─── Authorization ─────────────────────────────────────────
    role: str = Field(
        default="admin",
        description="Role: owner | admin | viewer"
    )
    #   owner  → full control, can manage admins
    #   admin  → can create interviews, manage candidates
    #   viewer → read-only access to reports

    # ─── Status ─────────────────────────────────────────────────
    is_active: bool = Field(default=True, description="Whether the account is active")
    last_login_at: Optional[datetime] = Field(None, description="Last login timestamp")

    # ─── Timestamps ─────────────────────────────────────────────
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # ─── Audit / Soft Delete ────────────────────────────────────
    deleted_at: Optional[datetime] = Field(None, description="Soft delete timestamp")
    deleted_by: Optional[str] = Field(None, description="Admin email or ID who deleted this user")

    class Settings:
        name = "admins"
        use_state_management = True

    class Config:
        json_schema_extra = {
            "example": {
                "company_id": "507f1f77bcf86cd799439011",
                "email": "admin@pinestack.com",
                "name": "Ravi Kumar",
                "role": "admin",
                "is_active": True
            }
        }

    @staticmethod
    def get_password_hash(password: str) -> str:
        """Hash a plaintext password."""
        return pwd_context.hash(password)

    def verify_password(self, password: str) -> bool:
        """Verify a plaintext password against the stored hash."""
        return pwd_context.verify(password, self.hashed_password)

    async def update_last_login(self):
        """Update last login timestamp."""
        self.last_login_at = datetime.now(timezone.utc)
        await self.save()
