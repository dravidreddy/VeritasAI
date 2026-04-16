"""
Admin API routes for HR to manage interviews.
V2 — All question endpoints use QuestionBank. Legacy Question/InterviewSession removed.
"""
from typing import List, Optional
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, EmailStr
from beanie import PydanticObjectId
from datetime import datetime, timezone

from app.models.candidate import Candidate
from app.models.interview_attempt import InterviewAttempt
from app.models.interview import Interview
from app.models.question_bank import QuestionBank, SYSTEM_COMPANY_ID
from app.models.admin import AdminUser
from app.services.interview_service import get_interview_service, InterviewError
from app.services.email_service import get_email_service
from app.config import get_settings
from app.core.security import create_magic_link_token
from app.api.v1.admin_auth import get_current_admin

router = APIRouter()
settings = get_settings()


# ==================== Request/Response Models ====================

class CreateInterviewRequest(BaseModel):
    """Request to create a new interview for a candidate."""
    email: EmailStr
    name: str
    phone: Optional[str] = None
    position: Optional[str] = None
    level: str = "mid"  # junior, mid, senior, lead, executive
    module_type: str = "technical"
    metadata: Optional[dict] = None

class CreateRoleLinkRequest(BaseModel):
    role: str
    experience_level: str
    selected_hr_questions: List[str]
    selected_tech_questions: List[str]

class CreateRoleLinkResponse(BaseModel):
    id: str
    hr_magic_link: str
    tech_magic_link: str


class CreateInterviewResponse(BaseModel):
    """Response after creating an interview."""
    interview_id: str
    candidate_id: str
    magic_link: str
    expires_at: datetime
    email_sent: bool


class InterviewListItem(BaseModel):
    """Interview item for listing."""
    id: str
    candidate_name: str
    candidate_email: str
    module_type: str
    position: Optional[str] = None
    status: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    magic_link: Optional[str] = None


class InterviewDetail(BaseModel):
    """Detailed interview information."""
    id: str
    candidate: dict
    module_type: str
    status: str
    progress: dict
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    export_data: Optional[dict] = None


class SeedQuestionsResponse(BaseModel):
    """Response after seeding questions."""
    message: str
    questions_created: int


# ==================== Admin Endpoints ====================

@router.post("/interviews", response_model=CreateInterviewResponse)
async def create_interview(request: CreateInterviewRequest, current_admin: AdminUser = Depends(get_current_admin)):
    """
    Create a new interview for a candidate.
    
    - Creates candidate if not exists
    - Creates interview session
    - Sends magic link email
    """
    interview_service = get_interview_service()
    email_service = get_email_service()
    
    # Find or create candidate safely scoped to this company
    candidate = await Candidate.find_one({
        "email": request.email,
        "company_id": current_admin.company_id
    })
    
    if not candidate:
        candidate = Candidate(
            email=request.email,
            name=request.name,
            phone=request.phone,
            metadata=request.metadata or {},
            company_id=current_admin.company_id,
            created_by_admin=current_admin.id
        )
        await candidate.insert()
    
    # Check for existing active attempt
    existing = await InterviewAttempt.find_one({
        "candidate_id": candidate.id,
        "company_id": current_admin.company_id,
        "status": {"$in": ["pending", "active", "paused"]}
    })
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Candidate already has an active interview attempt"
        )
    
    try:
        # Create interview attempt
        attempt, token = await interview_service.create_interview_attempt(
            candidate_id=candidate.id,
            company_id=current_admin.company_id,
            role=request.position or "Generic Role",
            experience_level=request.level,
            module_type=request.module_type,
            created_by_admin=current_admin.id
        )
        
        # Build magic link
        magic_link = f"{settings.frontend_url}/interview/start/{token}"
        
        # Send email
        email_sent = await email_service.send_magic_link(
            to_email=candidate.email,
            candidate_name=candidate.name,
            magic_link=magic_link,
            position=request.position
        )
        
        return CreateInterviewResponse(
            interview_id=str(attempt.id),
            candidate_id=str(candidate.id),
            magic_link=magic_link,
            expires_at=attempt.token_expires_at,
            email_sent=email_sent
        )
        
    except InterviewError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/interviews", response_model=List[InterviewListItem])
async def list_interviews(
    status: Optional[str] = None,
    limit: int = 50,
    skip: int = 0,
    current_admin: AdminUser = Depends(get_current_admin)
):
    """List interview sessions created by the current admin's company."""
    query = {"company_id": current_admin.company_id}
    if status:
        query["status"] = status
    
    attempts = await InterviewAttempt.find(query).skip(skip).limit(limit).to_list()
    
    result = []
    for attempt in attempts:
        candidate = await Candidate.get(attempt.candidate_id)
        if candidate:
            position = candidate.metadata.get("position", "Unassigned") if candidate.metadata else "Unassigned"
            magic_link = f"{settings.frontend_url}/interview/start/{attempt.auth_token}"
            
            # Find module type by looking at the parent Interview template
            interview = await Interview.get(attempt.interview_id)
            mod_type = interview.modules[0].module_type if interview and interview.modules else "generic"
            
            result.append(InterviewListItem(
                id=str(attempt.id),
                candidate_name=candidate.name,
                candidate_email=candidate.email,
                module_type=mod_type,
                position=position,
                status=attempt.status,
                created_at=attempt.created_at,
                completed_at=attempt.completed_at,
                magic_link=magic_link
            ))
    
    return result

@router.get("/interviews/by-role")
async def list_interviews_by_role(current_admin: AdminUser = Depends(get_current_admin)):
    """List interviews grouped by role, scoped to current admin's company."""
    attempts = await InterviewAttempt.find({"company_id": current_admin.company_id}).to_list()
    
    roles = {}
    for attempt in attempts:
        candidate = await Candidate.get(attempt.candidate_id)
        if not candidate:
            continue
        position = candidate.metadata.get("position", "Unassigned") if candidate.metadata else "Unassigned"
        magic_link = f"{settings.frontend_url}/interview/start/{attempt.auth_token}"
        
        interview = await Interview.get(attempt.interview_id)
        mod_type = interview.modules[0].module_type if interview and interview.modules else "generic"
        
        if position not in roles:
            roles[position] = {"position": position, "module_type": mod_type, "candidates": [], "magic_links": []}
        
        roles[position]["candidates"].append({
            "session_id": str(attempt.id),
            "candidate_name": candidate.name,
            "candidate_email": candidate.email,
            "status": attempt.status,
            "created_at": attempt.created_at.isoformat() if attempt.created_at else None,
            "completed_at": attempt.completed_at.isoformat() if attempt.completed_at else None,
            "magic_link": magic_link
        })
        
        if magic_link not in roles[position]["magic_links"]:
            roles[position]["magic_links"].append(magic_link)
    
    return list(roles.values())


@router.get("/analytics")
async def get_analytics(current_admin: AdminUser = Depends(get_current_admin)):
    """Get candidate analytics leaderboard based on LLM Groq grading."""
    attempts = await InterviewAttempt.find(
        {"status": "completed", "company_id": current_admin.company_id, "overall_evaluation": {"$ne": None}}
    ).sort("-overall_evaluation.percentage").to_list()
    
    result = []
    for a in attempts:
        candidate = await Candidate.get(a.candidate_id)
        interview = await Interview.get(a.interview_id)
        if candidate and interview:
            result.append({
                "session_id": str(a.id),
                "candidate_name": candidate.name,
                "role": interview.experience_level or "Unassigned",
                "ai_score": a.overall_evaluation.percentage if a.overall_evaluation else 0
            })
    return result


@router.get("/interviews/{interview_id}", response_model=InterviewDetail)
async def get_interview(interview_id: str, current_admin: AdminUser = Depends(get_current_admin)):
    """Get detailed information about an interview."""
    try:
        attempt = await InterviewAttempt.get(PydanticObjectId(interview_id))
    except:
        raise HTTPException(status_code=404, detail="Interview not found")
    
    if not attempt or attempt.company_id != current_admin.company_id:
        raise HTTPException(status_code=404, detail="Interview not found")
    
    candidate = await Candidate.get(attempt.candidate_id)
    interview_service = get_interview_service()
    progress = await interview_service.get_progress(attempt)
    
    interview = await Interview.get(attempt.interview_id)
    mod_type = interview.modules[attempt.current_module_index].module_type if interview and interview.modules else "generic"
    
    # Map back overall evaluation for export_data compatibility in dashboard
    export_data = {}
    if attempt.overall_evaluation:
        export_data["ai_evaluation"] = {
            "overall_score": attempt.overall_evaluation.percentage,
            "feedback": attempt.overall_evaluation.summary
        }
    
    return InterviewDetail(
        id=str(attempt.id),
        candidate={
            "id": str(candidate.id) if candidate else None,
            "name": candidate.name if candidate else "Unknown",
            "email": candidate.email if candidate else "Unknown"
        },
        module_type=mod_type,
        status=attempt.status,
        progress=progress,
        created_at=attempt.created_at,
        started_at=attempt.started_at,
        completed_at=attempt.completed_at,
        export_data=export_data
    )


@router.delete("/interviews/{interview_id}")
async def cancel_interview(interview_id: str, current_admin: AdminUser = Depends(get_current_admin)):
    """Cancel/expire an interview session."""
    try:
        attempt = await InterviewAttempt.get(PydanticObjectId(interview_id))
    except:
        raise HTTPException(status_code=404, detail="Interview not found")
    
    if not attempt or attempt.company_id != current_admin.company_id:
        raise HTTPException(status_code=404, detail="Interview not found")
    
    if attempt.status == "completed":
        raise HTTPException(status_code=400, detail="Cannot cancel completed interview")
    
    await attempt.mark_expired()
    
    return {"message": "Interview cancelled successfully"}


@router.post("/seed-questions", response_model=SeedQuestionsResponse)
async def seed_technical_questions():
    """
    DEPRECATED: Use the `python -m scripts.ingest_questions` CLI script instead.
    This endpoint is retained for backward compatibility but no longer seeds data.
    """
    return SeedQuestionsResponse(
        message="Deprecated. Use 'python -m scripts.ingest_questions' to seed from QuestionBank files.",
        questions_created=0
    )

@router.post("/reset-technical-questions")
async def reset_technical_questions():
    """DEPRECATED: Technical questions are now managed via QuestionBank."""
    return {"message": "Deprecated. Manage questions via the Question Bank endpoints."}


# Predefined roles and experience levels
VALID_ROLES = [
    "Backend Engineer", "Frontend Engineer", "Full Stack Engineer",
    "AI Engineer", "Data Engineer", "DevOps Engineer",
    "Cloud Engineer", "Software Engineer", "QA Engineer", "Mobile Engineer"
]
VALID_EXPERIENCE_LEVELS = [
    "entry", "junior", "mid", "senior", "lead"
]


class AddQuestionRequest(BaseModel):
    """Request to add a question to the question bank."""
    type: str  # hr | technical
    category: str
    question_text: str
    role: str
    experience_level: str
    difficulty: str = "medium"
    tags: List[str] = []
    is_skippable: bool = True
    options: Optional[List[dict]] = None
    ideal_answer: Optional[str] = None
    evaluation_hints: Optional[str] = None
    suggested_duration_seconds: int = 120


class AddQuestionsRequest(BaseModel):
    """Bulk add questions."""
    questions: List[AddQuestionRequest]


class UpdateQuestionRequest(BaseModel):
    """Request to update a question."""
    question_text: Optional[str] = None
    category: Optional[str] = None
    role: Optional[str] = None
    experience_level: Optional[str] = None
    type: Optional[str] = None
    difficulty: Optional[str] = None
    tags: Optional[List[str]] = None
    is_skippable: Optional[bool] = None
    options: Optional[List[dict]] = None
    ideal_answer: Optional[str] = None
    evaluation_hints: Optional[str] = None
    suggested_duration_seconds: Optional[int] = None
    is_active: Optional[bool] = None


@router.get("/questions")
async def list_questions(
    module_type: Optional[str] = None,
    role: Optional[str] = None,
    experience_level: Optional[str] = None,
    category: Optional[str] = None,
    is_active: bool = True
):
    """List questions from the QuestionBank with optional filters."""
    query = {"is_active": is_active, "deleted_at": None}
    if module_type:
        query["type"] = module_type
    if role:
        query["role"] = role
    if experience_level:
        query["experience_level"] = experience_level
    if category:
        query["category"] = category

    questions = await QuestionBank.find(query).sort("+category", "+difficulty").to_list()
    return [
        {
            "id": str(q.id),
            "module_type": q.type,
            "type": q.type,
            "category": q.category,
            "question_text": q.question_text,
            "role": q.role,
            "experience_level": q.experience_level,
            "difficulty": q.difficulty,
            "tags": q.tags,
            "is_skippable": q.is_skippable,
            "is_active": q.is_active,
            "options": [opt.model_dump() for opt in q.options] if q.options else None,
            "ideal_answer": q.ideal_answer,
            "evaluation_hints": q.evaluation_hints,
            "suggested_duration_seconds": q.suggested_duration_seconds,
            "created_at": q.created_at
        }
        for q in questions
    ]


@router.get("/questions/meta")
async def get_question_meta():
    """Get available roles, experience levels, and categories — aligned with QuestionBank enums."""
    return {
        "roles": VALID_ROLES,
        "experience_levels": VALID_EXPERIENCE_LEVELS,
        "types": ["hr", "technical"],
        "module_types": ["hr", "technical"],
        "categories": {
            "hr": ["introduction", "experience", "behavioral", "situational",
                   "strengths_weaknesses", "compensation", "availability"],
            "technical": ["mcq", "scenario", "coding", "system_design", "theoretical"]
        },
        "difficulties": ["easy", "medium", "hard"]
    }


@router.post("/questions")
async def add_questions(request: AddQuestionsRequest, current_admin: AdminUser = Depends(get_current_admin)):
    """Add one or more questions to the QuestionBank."""
    created = []
    for q in request.questions:
        question = QuestionBank(
            company_id=current_admin.company_id,
            type=q.type,
            category=q.category,
            question_text=q.question_text,
            role=q.role,
            experience_level=q.experience_level,
            difficulty=q.difficulty,
            tags=q.tags,
            is_skippable=q.is_skippable,
            options=q.options,
            ideal_answer=q.ideal_answer,
            evaluation_hints=q.evaluation_hints,
            suggested_duration_seconds=q.suggested_duration_seconds,
            created_by=current_admin.id,
        )
        await question.insert()
        created.append(str(question.id))

    return {"message": f"{len(created)} question(s) added", "ids": created}


@router.put("/questions/{question_id}")
async def update_question(question_id: str, request: UpdateQuestionRequest, current_admin: AdminUser = Depends(get_current_admin)):
    """Update a question in the QuestionBank."""
    try:
        question = await QuestionBank.get(PydanticObjectId(question_id))
    except Exception:
        raise HTTPException(status_code=404, detail="Question not found")

    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    update_data = request.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        setattr(question, key, val)
    question.updated_at = datetime.now(timezone.utc)
    question.version += 1
    await question.save()

    return {"message": "Question updated", "id": str(question.id)}


@router.delete("/questions/{question_id}")
async def delete_question(question_id: str, current_admin: AdminUser = Depends(get_current_admin)):
    """Soft-delete a question (sets is_active=False, records deleted_at)."""
    try:
        question = await QuestionBank.get(PydanticObjectId(question_id))
    except Exception:
        raise HTTPException(status_code=404, detail="Question not found")

    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    await question.soft_delete(admin_id=current_admin.id)

    return {"message": "Question deleted", "id": str(question.id)}


# Backward-compatible endpoint — now queries QuestionBank
@router.get("/questions/{module_type}")
async def list_questions_by_module(module_type: str):
    """List all active questions for a module type (hr or technical)."""
    questions = await QuestionBank.find(
        {"type": module_type, "is_active": True, "deleted_at": None}
    ).sort("+category", "+difficulty").to_list()
    return [
        {
            "id": str(q.id),
            "category": q.category,
            "question_text": q.question_text,
            "role": q.role,
            "experience_level": q.experience_level,
            "difficulty": q.difficulty,
            "is_skippable": q.is_skippable
        }
        for q in questions
    ]



from app.models.role_link import RoleLink

@router.post("/role-links", response_model=CreateRoleLinkResponse)
async def create_role_link(
    request: CreateRoleLinkRequest,
    current_admin: AdminUser = Depends(get_current_admin)
):
    """
    Create a generic Role-based interview link using JWTs, and save the history.
    """
    hr_token = create_magic_link_token(
        role=request.role,
        experience_level=request.experience_level,
        module_type="hr",
        question_ids=request.selected_hr_questions,
        created_by_admin=str(current_admin.id)
    )
    
    tech_token = create_magic_link_token(
        role=request.role,
        experience_level=request.experience_level,
        module_type="technical",
        question_ids=request.selected_tech_questions,
        created_by_admin=str(current_admin.id)
    )
    
    hr_magic_link = f"{settings.frontend_url}/?token={hr_token}"
    tech_magic_link = f"{settings.frontend_url}/?token={tech_token}"
    
    db_link = RoleLink(
        role=request.role,
        experience_level=request.experience_level,
        hr_magic_link=hr_magic_link,
        tech_magic_link=tech_magic_link,
        selected_hr_questions=request.selected_hr_questions,
        selected_tech_questions=request.selected_tech_questions,
        created_by_admin=str(current_admin.id)
    )
    await db_link.insert()
    
    return CreateRoleLinkResponse(
        id=str(db_link.id),
        hr_magic_link=hr_magic_link,
        tech_magic_link=tech_magic_link
    )

@router.get("/role-links")
async def get_role_links(current_admin: AdminUser = Depends(get_current_admin)):
    """Get all previously generated role links for this admin."""
    links = await RoleLink.find(RoleLink.created_by_admin == str(current_admin.id)).sort("-created_at").to_list()
    return [
        {
            "id": str(L.id),
            "role": L.role,
            "experience_level": L.experience_level,
            "hr_magic_link": L.hr_magic_link,
            "tech_magic_link": L.tech_magic_link,
            "created_at": L.created_at
        } for L in links
    ]

@router.delete("/role-links/{link_id}")
async def delete_role_link(link_id: str, current_admin: AdminUser = Depends(get_current_admin)):
    """Delete a generated role link from history."""
    try:
        link = await RoleLink.get(PydanticObjectId(link_id))
    except Exception:
        raise HTTPException(status_code=404)
        
    if not link or link.created_by_admin != str(current_admin.id):
        raise HTTPException(status_code=404)
        
    await link.delete()
    return {"message": "Deleted"}

@router.get("/question-bank-options")
async def get_question_bank_options():
    """
    Get all available roles, experience levels, and their questions from the QuestionBank.
    Useful for populating the Admin UI dropdowns when creating a Role Link.
    """
    questions = await QuestionBank.find(
        {"is_active": True, "deleted_at": None}
    ).to_list()

    roles = {}  # dict of role -> dict of exp -> {"hr": [], "technical": []}

    for q in questions:
        if not q.role or not q.experience_level:
            continue

        if q.role not in roles:
            roles[q.role] = {}
        if q.experience_level not in roles[q.role]:
            roles[q.role][q.experience_level] = {"hr": [], "technical": []}

        dict_q = {
            "id": str(q.id),
            "text": q.question_text,
            "category": q.category,
            "difficulty": q.difficulty,
            "duration": q.suggested_duration_seconds
        }

        if q.type == "hr":
            roles[q.role][q.experience_level]["hr"].append(dict_q)
        else:
            roles[q.role][q.experience_level]["technical"].append(dict_q)

    response = []
    for role_name, exps in roles.items():
        exp_data = []
        for exp, modules in exps.items():
            exp_data.append({
                "experience_level": exp,
                "hr_questions": modules["hr"],
                "tech_questions": modules["technical"]
            })
        response.append({
            "role": role_name,
            "experiences": exp_data
        })

    return response


# ==================== Level Management (DEPRECATED — V1 Legacy) ====================
# These endpoints are retained for backward compatibility but return deprecation notices.
# V2 architecture uses QuestionBank with experience_level field instead of separate Level collections.

@router.get("/levels")
async def list_levels():
    """DEPRECATED: Experience levels are now part of QuestionBank schema."""
    return [
        {"level": lvl, "display_name": lvl.capitalize(), "is_active": True}
        for lvl in VALID_EXPERIENCE_LEVELS
    ]

@router.get("/levels/{level}/questions")
async def get_level_questions(level: str):
    """DEPRECATED: Returns QuestionBank questions filtered by experience_level."""
    questions = await QuestionBank.find(
        {"experience_level": level, "is_active": True, "deleted_at": None}
    ).sort("+category").to_list()
    return [
        {
            "id": str(q.id),
            "question_text": q.question_text,
            "category": q.category,
            "type": q.type,
            "role": q.role,
            "is_skippable": q.is_skippable,
            "suggested_duration_seconds": q.suggested_duration_seconds
        }
        for q in questions
    ]

@router.post("/seed-levels")
async def seed_interview_levels():
    """DEPRECATED: Use 'python -m scripts.ingest_questions' to seed from QuestionBank files."""
    return {
        "message": "Deprecated. Use 'python -m scripts.ingest_questions' to seed questions.",
        "levels_created": 0,
        "questions_created": 0
    }


@router.get("/candidates")
async def list_candidates(current_admin: AdminUser = Depends(get_current_admin)):
    """List candidates scoped to current admin's company."""
    candidates = await Candidate.find(
        {"company_id": current_admin.company_id}
    ).to_list()
    result = []
    for c in candidates:
        attempts = await InterviewAttempt.find(
            {"candidate_id": c.id, "company_id": current_admin.company_id}
        ).to_list()
        result.append({
            "id": str(c.id),
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "created_at": c.created_at,
            "sessions": [
                {
                    "id": str(a.id),
                    "status": a.status,
                    "created_at": a.created_at,
                    "started_at": a.started_at,
                    "completed_at": a.completed_at,
                    "current_question_index": a.current_question_index
                }
                for a in attempts
            ]
        })
    return result


@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: str, current_admin: AdminUser = Depends(get_current_admin)):
    """Get detailed candidate information."""
    try:
        candidate = await Candidate.get(PydanticObjectId(candidate_id))
    except Exception:
        raise HTTPException(status_code=404, detail="Candidate not found")

    if not candidate or candidate.company_id != current_admin.company_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

    attempts = await InterviewAttempt.find(
        {"candidate_id": candidate.id, "company_id": current_admin.company_id}
    ).to_list()

    # Look up interview template for each attempt to get module_type
    sessions_data = []
    for a in attempts:
        interview = await Interview.get(a.interview_id)
        mod_type = interview.modules[0].module_type if interview and interview.modules else "generic"
        sessions_data.append({
            "id": str(a.id),
            "status": a.status,
            "module_type": mod_type,
            "created_at": a.created_at,
            "started_at": a.started_at,
            "completed_at": a.completed_at,
            "current_question_index": a.current_question_index
        })

    return {
        "id": str(candidate.id),
        "name": candidate.name,
        "email": candidate.email,
        "phone": candidate.phone,
        "metadata": candidate.metadata,
        "created_at": candidate.created_at,
        "sessions": sessions_data
    }

