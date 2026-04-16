"""
Interview service - manages interview flow and business logic natively on V2 models.
"""
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Tuple
from beanie import PydanticObjectId

from app.config import get_settings
from app.models.candidate import Candidate
from app.models.interview_attempt import InterviewAttempt, Response
from app.models.interview import Interview, InterviewModule, QuestionSnapshot
from app.models.question_bank import QuestionBank, SYSTEM_COMPANY_ID
from app.services.storage_service import get_storage_service
from app.core.security import create_magic_link_token, calculate_token_expiry, generate_session_id

logger = logging.getLogger(__name__)
settings = get_settings()


class InterviewService:
    """Service for managing interview flow via V2 Attempt models."""
    
    def __init__(self):
        self.storage_service = get_storage_service()
    
    # ==================== Session Management ====================
    
    async def create_interview_attempt(
        self,
        candidate_id: PydanticObjectId,
        company_id: PydanticObjectId,
        role: str,
        experience_level: str,
        module_type: str = "hr",
        created_by_admin: Optional[PydanticObjectId] = None
    ) -> Tuple[InterviewAttempt, str]:
        """
        Create a new interview attempt for a candidate.
        Dynamically provisions an Interview Template if one doesn't exist for this role.
        """
        # 1. Setup the Template
        interview = await Interview.find_one({
            "company_id": company_id, 
            "role": role, 
            "experience_level": experience_level,
            "is_active": True
        })
        
        if not interview:
            # Dynamically provision an Interview Template using QuestionBank
            qb_questions = await QuestionBank.get_for_role(
                company_id=company_id,
                q_type=module_type,
                role=role,
                experience_level=experience_level
            )
            
            if not qb_questions:
                # Fallback to system defaults if no matching role questions
                qb_questions = await QuestionBank.find({
                    "company_id": SYSTEM_COMPANY_ID,
                    "type": module_type
                }).to_list()
                
            if not qb_questions:
                raise InterviewError(f"No questions configured in QuestionBank for {module_type}")
                
            snapshots = [q.to_snapshot(order_index=i) for i, q in enumerate(qb_questions)]
            
            module = InterviewModule(
                module_type=module_type,
                title=f"{module_type.capitalize()} Interview",
                order=0,
                questions=[QuestionSnapshot(**s) for s in snapshots]
            )
            
            interview = Interview(
                company_id=company_id,
                title=f"{role} - {experience_level.capitalize()}",
                role=role,
                experience_level=experience_level,
                magic_link_token=generate_session_id(),
                magic_link_expires_at=calculate_token_expiry(),
                modules=[module],
                created_by=created_by_admin or company_id
            )
            await interview.insert()
            logger.info(f"Provisioned new Interview Template {interview.id} for {role}")

        # 2. Spawn the Attempt
        token = generate_session_id()
        attempt = InterviewAttempt(
            company_id=company_id,
            interview_id=interview.id,
            candidate_id=candidate_id,
            auth_token=token,
            token_expires_at=calculate_token_expiry(),
            current_module_index=0,
            current_question_index=0,
            status="pending"
        )
        await attempt.insert()
        
        logger.info(f"Created interview attempt: {attempt.id} for candidate: {candidate_id}")
        return attempt, token
    
    async def start_session(
        self,
        attempt: InterviewAttempt,
        browser_info: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> InterviewAttempt:
        """Start an interview attempt."""
        if attempt.status == "active":
            await attempt.update_activity()
            return attempt
        
        if attempt.status not in ["pending", "paused"]:
            raise InterviewError(f"Cannot start attempt in status: {attempt.status}")
        
        if attempt.status == "paused" and not attempt.can_resume(settings.session_timeout_minutes):
            attempt.current_question_index = 0
            attempt.behavioral_tracking.events.append({
                "event_type": "connection_drop",
                "timestamp": datetime.now(timezone.utc)
            })
            logger.info(f"Attempt {attempt.id} restarted due to timeout")
        
        attempt.status = "active"
        attempt.started_at = attempt.started_at or datetime.now(timezone.utc)
        attempt.last_activity_at = datetime.now(timezone.utc)
        attempt.browser_info = browser_info
        attempt.ip_address = ip_address
        
        await attempt.save()
        return attempt
    
    async def pause_session(self, attempt: InterviewAttempt) -> InterviewAttempt:
        if attempt.status != "active":
            raise InterviewError(f"Cannot pause session in status: {attempt.status}")
        
        attempt.status = "paused"
        await attempt.save()
        return attempt
    
    async def check_session_timeout(self, attempt: InterviewAttempt) -> bool:
        if not attempt.last_activity_at:
            return False
        elapsed = (datetime.now(timezone.utc) - attempt.last_activity_at).total_seconds()
        return elapsed > (settings.session_timeout_minutes * 60)
    
    # ==================== Question Flow ====================
    
    async def get_current_question(
        self,
        attempt: InterviewAttempt
    ) -> Optional[QuestionSnapshot]:
        """Get the current question from the parent Interview template."""
        interview = await Interview.get(attempt.interview_id)
        if not interview:
            return None
            
        module = interview.get_module(attempt.current_module_index)
        if not module:
            return None
            
        if attempt.current_question_index >= len(module.questions):
            return None
            
        return module.questions[attempt.current_question_index]
    
    async def get_next_question(
        self,
        attempt: InterviewAttempt
    ) -> Optional[QuestionSnapshot]:
        attempt.current_question_index += 1
        await attempt.save()
        return await self.get_current_question(attempt)
    
    async def get_progress(self, attempt: InterviewAttempt) -> dict:
        interview = await Interview.get(attempt.interview_id)
        total_questions = interview.get_total_questions() if interview else 1
        
        return {
            "current_question": attempt.current_question_index + 1,
            "total_questions": total_questions,
            "percentage": round((attempt.current_question_index / total_questions) * 100, 1),
            "status": attempt.status
        }
    
    # ==================== Answer Processing ====================
    
    async def get_presigned_upload_url(
        self,
        attempt: InterviewAttempt,
        question_id: str,
        file_extension: str = "webm"
    ) -> dict:
        """Generate presigned S3 URL ensuring the tenant barrier is passed to blob storage."""
        return self.storage_service.generate_presigned_upload_url(
            tenant_id=str(attempt.company_id),
            session_id=str(attempt.id),
            question_id=question_id,
            file_extension=file_extension
        )

    async def submit_audio_answer_from_s3(
        self,
        attempt: InterviewAttempt,
        question: QuestionSnapshot,
        s3_key: str,
        duration_seconds: int
    ) -> str:
        """
        Process an answer after frontend directly uploads audio to S3.
        Atomically pushes a Response dictionary into the responses array of InterviewAttempt.
        """
        await attempt.update_activity()
        s3_url = self.storage_service.get_public_url(s3_key)
        
        response = Response(
            module_index=attempt.current_module_index,
            question_index=attempt.current_question_index,
            source_question_id=question.source_question_id,
            transcription="[Processing Audio...]",
            audio_url=s3_url,
            audio_duration_seconds=float(duration_seconds),
            duration_seconds=duration_seconds,
            was_skipped=False
        )
        
        # Atomic push with idempotency constraint to avoid rapid duplicate submissions
        result = await InterviewAttempt.get_motor_collection().update_one(
            {
                "_id": attempt.id,
                "responses.source_question_id": {"$ne": question.source_question_id}
            },
            {"$push": {"responses": response.model_dump(exclude_none=True)}}
        )
        if result.modified_count == 0:
            raise InterviewError("Response already submitted for this question.")
        
        from app.core.event_bus import get_event_bus
        eb = get_event_bus()
        payload = {
            "attempt_id": str(attempt.id),
            "response_id": response.response_id,
            "interview_id": str(attempt.interview_id), # kept for Rabbit routing compat
            "question_id": str(question.source_question_id),
            "s3_key": s3_key,
            "s3_url": s3_url,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        await eb.publish("interview.audio_uploaded", payload)
        
        logger.info(f"Pushed Response {response.response_id} into Attempt {attempt.id}. Published event.")
        return response.response_id
    
    async def submit_mcq_answer(
        self,
        attempt: InterviewAttempt,
        question: QuestionSnapshot,
        selected_option_index: int,
        duration_seconds: int
    ) -> str:
        """Process MCQ answer and update Attempt responses atomically."""
        await attempt.update_activity()
        
        # Determine correctness based on snapshot options
        is_correct = False
        text_answer = f"Option {selected_option_index}"
        if question.options and 0 <= selected_option_index < len(question.options):
            selected_opt = question.options[selected_option_index]
            is_correct = selected_opt.get("is_correct", False)
            text_answer = selected_opt.get("text", text_answer)
            
        score = question.max_score if is_correct else 0
        
        response = Response(
            module_index=attempt.current_module_index,
            question_index=attempt.current_question_index,
            source_question_id=question.source_question_id,
            text_answer=text_answer,
            score=score,
            duration_seconds=duration_seconds,
            was_skipped=False
        )
        
        result = await InterviewAttempt.get_motor_collection().update_one(
            {
                "_id": attempt.id,
                "responses.source_question_id": {"$ne": question.source_question_id}
            },
            {"$push": {"responses": response.model_dump(exclude_none=True)}}
        )
        if result.modified_count == 0:
            raise InterviewError("Response already submitted for this question.")
        
        return response.response_id
        
    async def submit_code_answer(
        self,
        attempt: InterviewAttempt,
        question: QuestionSnapshot,
        code_text: str,
        duration_seconds: int
    ) -> str:
        """Process Code answer and update Attempt responses atomically."""
        await attempt.update_activity()
        
        response = Response(
            module_index=attempt.current_module_index,
            question_index=attempt.current_question_index,
            source_question_id=question.source_question_id,
            text_answer=code_text,
            duration_seconds=duration_seconds,
            was_skipped=False
        )
        
        result = await InterviewAttempt.get_motor_collection().update_one(
            {
                "_id": attempt.id,
                "responses.source_question_id": {"$ne": question.source_question_id}
            },
            {"$push": {"responses": response.model_dump(exclude_none=True)}}
        )
        if result.modified_count == 0:
            raise InterviewError("Response already submitted for this question.")
        
        return response.response_id
    
    async def skip_question(
        self,
        attempt: InterviewAttempt,
        question: QuestionSnapshot
    ) -> str:
        """Skip the current question and append empty skipped response."""
        if not question.is_skippable:
            raise InterviewError("This question cannot be skipped")
        
        await attempt.update_activity()
        
        response = Response(
            module_index=attempt.current_module_index,
            question_index=attempt.current_question_index,
            source_question_id=question.source_question_id,
            was_skipped=True
        )
        
        result = await InterviewAttempt.get_motor_collection().update_one(
            {
                "_id": attempt.id,
                "responses.source_question_id": {"$ne": question.source_question_id}
            },
            {"$push": {"responses": response.model_dump(exclude_none=True)}}
        )
        if result.modified_count == 0:
            raise InterviewError("Response already submitted for this question.")
        return response.response_id
    
    # ==================== Session Completion ====================
    
    async def complete_interview(self, attempt: InterviewAttempt) -> dict:
        """Complete the interview and prep it for Final Evaluation Worker."""
        await attempt.mark_completed()
        
        from app.core.event_bus import get_event_bus
        eb = get_event_bus()
        await eb.publish("interview.completed", {"attempt_id": str(attempt.id)})
        
        logger.info(f"Interview attempt completed: {attempt.id}. Published event.")
        
        # Temporary basic export data for UX
        return {
            "interview_id": str(attempt.id),
            "status": "completed",
            "completed_at": attempt.completed_at.isoformat() if attempt.completed_at else None,
            "total_duration_seconds": attempt.total_duration_seconds
        }

class InterviewError(Exception):
    pass

_interview_service: Optional[InterviewService] = None

def get_interview_service() -> InterviewService:
    global _interview_service
    if _interview_service is None:
        _interview_service = InterviewService()
    return _interview_service
