"""
MongoDB database connection and initialization using Motor (async driver).
V2 — Redesigned for multi-tenant schema with 6 core collections + Invitations.
Includes all 16 Schema Hardening features (TTL, Partial Indexes, Versioning chains).
"""
from motor.motor_asyncio import AsyncIOMotorClient
from beanie import init_beanie
import logging

from app.config import get_settings
from app.models.company import Company
from app.models.admin import AdminUser
from app.models.question_bank import QuestionBank
from app.models.interview import Interview
from app.models.interview_invitation import InterviewInvitation
from app.models.candidate import Candidate
from app.models.interview_attempt import InterviewAttempt
from app.models.role_link import RoleLink

logger = logging.getLogger(__name__)
settings = get_settings()

client: AsyncIOMotorClient = None


async def init_db():
    """Initialize database connection and Beanie ODM."""
    global client
    try:
        client = AsyncIOMotorClient(settings.mongodb_uri)
        database = client[settings.mongodb_database]

        await init_beanie(
            database=database,
            document_models=[
                Company,
                AdminUser,
                QuestionBank,
                Interview,
                InterviewInvitation,
                Candidate,
                InterviewAttempt,
                RoleLink,
            ]
        )
        logger.info(f"Connected to MongoDB: {settings.mongodb_database}")
        await create_indexes()

    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        raise


async def create_indexes():
    """Create all database indexes (safe to call on startup)."""

    # 1. companies
    companies_col = Company.get_motor_collection()
    await companies_col.create_index("slug", unique=True)
    await companies_col.create_index("domain", sparse=True)

    # 2. admins
    admins_col = AdminUser.get_motor_collection()
    await admins_col.create_index([("company_id", 1), ("email", 1)], unique=True)
    await admins_col.create_index("email")

    # 3. question_bank
    qb_col = QuestionBank.get_motor_collection()
    await qb_col.create_index([
        ("company_id", 1), ("type", 1), ("role", 1),
        ("experience_level", 1), ("is_active", 1)
    ])
    await qb_col.create_index([("company_id", 1), ("tags", 1)])
    await qb_col.create_index([("company_id", 1), ("type", 1), ("category", 1)])
    await qb_col.create_index(
        [("question_text", "text"), ("tags", "text")], default_language="english"
    )
    # NOTE: Vector search index on `ideal_answer_embedding` must be created via Atlas UI

    # 4. interviews
    interviews_col = Interview.get_motor_collection()
    # Partial Index: Dashboard lookup for active, non-deleted interviews
    await interviews_col.create_index(
        [("company_id", 1), ("created_at", -1)],
        partialFilterExpression={"is_active": True, "deleted_at": None}
    )
    await interviews_col.create_index([("company_id", 1), ("role", 1), ("experience_level", 1)])
    await interviews_col.create_index("magic_link_token", unique=True)
    # Version chain traversal
    await interviews_col.create_index([("company_id", 1), ("parent_interview_id", 1)])

    # 5. interview_invitations (NEW)
    invites_col = InterviewInvitation.get_motor_collection()
    await invites_col.create_index([("company_id", 1), ("interview_id", 1), ("status", 1)])
    await invites_col.create_index([("company_id", 1), ("candidate_id", 1)])
    await invites_col.create_index("invitation_token", unique=True)
    await invites_col.create_index([("company_id", 1), ("email", 1), ("interview_id", 1)], unique=True)
    # TTL Index: Auto-delete expired unaccepted invitations
    await invites_col.create_index(
        "token_expires_at",
        expireAfterSeconds=0,
        partialFilterExpression={"status": "invited"}
    )

    # 6. candidates
    candidates_col = Candidate.get_motor_collection()
    await candidates_col.create_index([("company_id", 1), ("email", 1)], unique=True)
    await candidates_col.create_index([("company_id", 1), ("status", 1), ("created_at", -1)])

    # 7. interview_attempts
    attempts_col = InterviewAttempt.get_motor_collection()
    await attempts_col.create_index("auth_token", unique=True)
    await attempts_col.create_index([("company_id", 1), ("interview_id", 1), ("status", 1)])
    
    # Updated: Attempt limits now use attempt_number
    await attempts_col.create_index([("interview_id", 1), ("candidate_id", 1), ("attempt_number", 1)], unique=True)
    
    # New: Invitation lineage
    await attempts_col.create_index("invitation_id")
    
    # Partial Index: Actionable attempts for dashboard
    await attempts_col.create_index(
        [("company_id", 1), ("updated_at", -1)],
        partialFilterExpression={"status": {"$in": ["completed", "active"]}, "deleted_at": None}
    )
    
    await attempts_col.create_index([
        ("company_id", 1), ("interview_id", 1),
        ("status", 1), ("overall_evaluation.percentage", -1)
    ])
    # NOTE: Vector search index on `responses.answer_embedding` must be created via Atlas UI

    logger.info("V2.1 database indexes created successfully (with Partial, TTL, and Versioning support)")


async def close_db():
    """Close database connection."""
    global client
    if client:
        client.close()
        logger.info("MongoDB connection closed")


async def get_database():
    """Get database instance."""
    return client[settings.mongodb_database]
