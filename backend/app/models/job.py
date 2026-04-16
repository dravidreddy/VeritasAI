"""
Interview Level model for storing level-based HR questions.
Questions are the same across jobs but differ by experience level.
"""
from datetime import datetime
from typing import List, Optional, Literal
from beanie import Document, PydanticObjectId
from pydantic import Field


LevelType = Literal["junior", "mid", "senior", "lead", "executive"]


class InterviewLevel(Document):
    """Interview level with associated questions."""
    
    # Level info
    level: LevelType = Field(..., description="Experience level")
    display_name: str = Field(..., description="Display name e.g. 'Junior Level'")
    description: Optional[str] = Field(None, description="Level description")
    
    # Settings
    is_active: bool = Field(default=True, description="If level is active")
    years_experience_min: int = Field(default=0, description="Min years of experience")
    years_experience_max: Optional[int] = Field(None, description="Max years of experience")
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Settings:
        name = "interview_levels"
        indexes = ["level", "is_active"]
    
    async def get_questions(self) -> List["LevelQuestion"]:
        """Get all questions for this level, ordered."""
        return await LevelQuestion.find(
            {"level_id": self.id}
        ).sort("order_index").to_list()
    
    @classmethod
    async def get_by_level(cls, level: str) -> Optional["InterviewLevel"]:
        """Get interview level by level name."""
        return await cls.find_one({"level": level, "is_active": True})
    
    @classmethod
    async def get_active_levels(cls) -> List["InterviewLevel"]:
        """Get all active levels."""
        return await cls.find({"is_active": True}).sort("years_experience_min").to_list()


class LevelQuestion(Document):
    """Question for a specific interview level."""
    
    level_id: PydanticObjectId = Field(..., description="Parent level ID")
    level: str = Field(..., description="Level name for quick lookup")
    
    # Question content
    question_text: str = Field(..., description="The question to ask")
    category: str = Field(default="general", description="Question category")
    order_index: int = Field(default=0, description="Order in interview")
    
    # Settings
    is_required: bool = Field(default=True, description="If required to answer")
    expected_duration_seconds: int = Field(default=90, description="Expected answer time")
    
    # Active status
    is_active: bool = Field(default=True, description="If question is active")
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Settings:
        name = "level_questions"
        indexes = ["level_id", "level", "order_index"]
    
    @classmethod
    async def get_by_level(cls, level: str) -> List["LevelQuestion"]:
        """Get all active questions for a level."""
        return await cls.find(
            {"level": level, "is_active": True}
        ).sort("order_index").to_list()
    
    @classmethod
    async def count_by_level(cls, level: str) -> int:
        """Count questions for a level."""
        return await cls.find({"level": level, "is_active": True}).count()
