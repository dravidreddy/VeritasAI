from datetime import datetime
from typing import List
from beanie import Document
from pydantic import Field
from bson import ObjectId

class RoleLink(Document):
    """Database model for storing generated role-based magic links."""
    role: str = Field(..., description="Target role")
    experience_level: str = Field(..., description="Target experience level")
    hr_magic_link: str = Field(..., description="Shareable HR link")
    tech_magic_link: str = Field(..., description="Shareable Technical link")
    
    selected_hr_questions: List[str] = Field(default_factory=list)
    selected_tech_questions: List[str] = Field(default_factory=list)
    
    created_by_admin: str = Field(..., description="Admin ID who created this link")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Settings:
        name = "role_links"
        use_state_management = True
