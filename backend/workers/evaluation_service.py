import asyncio
import logging
from beanie import PydanticObjectId

from app.config import get_settings
from app.core.database import init_db
from app.core.event_bus import get_event_bus
from app.models.interview_attempt import InterviewAttempt
from app.models.interview import Interview
from app.services.groq_service import get_groq_service

from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("evaluation_service")
settings = get_settings()

embedding_model = None

async def handle_transcription_done(payload: dict):
    """
    Consumes 'interview.transcription_done' events.
    Evaluates a single answer using LLM, updates DB atomically, and emits 'evaluation_done'.
    """
    attempt_id = payload.get("attempt_id")
    response_id = payload.get("response_id")
    interview_id = payload.get("interview_id")
    question_id = payload.get("question_id")
    transcription_text = payload.get("transcription_text")
    
    logger.info(f"Processing transcription_done for Attempt {attempt_id}, Response {response_id}")
    
    if not all([attempt_id, response_id, interview_id, transcription_text]):
        logger.error("Missing fields in evaluation payload")
        return
        
    try:
        attempt = await InterviewAttempt.get(PydanticObjectId(attempt_id))
        interview = await Interview.get(PydanticObjectId(interview_id))
        
        if not attempt or not interview:
            logger.error("Attempt or Interview template not found")
            return
            
        # Find question snapshot from Template
        question_snapshot = None
        for mod in interview.modules:
            for q in mod.questions:
                if str(q.source_question_id) == question_id:
                    question_snapshot = q
                    break
            if question_snapshot:
                break
                
        if not question_snapshot:
            logger.error(f"QuestionSnapshot not found for {question_id}")
            return

        # Phase 4 Optimization: Semantic Over-filtering using Sentence Transformers
        reference_text = question_snapshot.ideal_answer or question_snapshot.evaluation_hints or question_snapshot.question_text
        answer_word_count = len(transcription_text.strip().split())
        
        sim = 0.0
        score = 0
        feedback = ""
        bypassed_llm = False
        
        if answer_word_count < 3:
            score = 0
            feedback = "Answer is too short or unintelligible. Unable to evaluate."
            logger.info("Bypassed Groq LLM: Answer too short.")
            bypassed_llm = True
        elif embedding_model and reference_text:
            encodings = embedding_model.encode([transcription_text, reference_text])
            sim = cosine_similarity([encodings[0]], [encodings[1]])[0][0]
            
            # Sub 0.15 similarity generally means totally off-topic or random noise
            if sim < 0.15:
                score = 0
                feedback = f"Answer was completely off-topic or irrelevant to the question. (Relevance: {sim:.2f})"
                logger.info(f"Bypassed Groq LLM: Low relevance semantic similarity {sim:.2f}")
                bypassed_llm = True
                
        if not bypassed_llm:
            # Prepare payload for Groq Service
            responses_payload = [{
                "question_id": question_id,
                "question_text": question_snapshot.question_text,
                "candidate_answer": transcription_text
            }]
            
            # Find candidate info for passing correct level
            groq = get_groq_service()
            eval_result = groq.evaluate_answers(
                module_type=interview.modules[attempt.current_module_index].module_type if interview.modules else "generic",
                candidate_level=interview.experience_level,
                responses=responses_payload
            )
            
            grades_map = eval_result.get("answer_grades", {})
            grade = grades_map.get(question_id)
            
            if grade:
                score = grade.get("ai_score", 0)
                feedback = grade.get("ai_feedback", "Evaluated via AI.")
            else:
                score = 0
                feedback = "Unable to extract grade from AI response."
        
        # Atomic MongoDB Positional Update for nested array Response
        await InterviewAttempt.find_one(
            {"_id": PydanticObjectId(attempt_id), "responses.response_id": response_id}
        ).update(
            {"$set": {
                "responses.$.score": int(score),
                "responses.$.feedback": feedback
            }}
        )
        
        logger.info(f"Successfully evaluated Response {response_id}. Score: {score}")
        
        # Emit downstream event for Real-Time UI / Analytics
        eb = get_event_bus()
        next_payload = {
            "attempt_id": attempt_id,
            "response_id": response_id,
            "interview_id": interview_id,
            "ai_score": score,
            "ai_feedback": feedback
        }
        await eb.publish("interview.evaluation_done", next_payload)
        
    except Exception as e:
        logger.error(f"Evaluation failed for {response_id}: {e}")
        raise e

async def start_worker():
    global embedding_model
    logger.info("Starting Evaluation Worker...")
    
    # Pre-warm local embedding model for AI optimization
    try:
        logger.info("Loading sentence-transformers all-MiniLM-L6-v2...")
        embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Embedding model loaded successfully.")
    except Exception as e:
        logger.error(f"Failed to load sentence-transformers: {e}")
        
    await init_db()
    eb = get_event_bus()
    await eb.consume(
        topic="interview.transcription_done",
        queue_name="q_evaluation_service",
        callback=handle_transcription_done,
        max_retries=3
    )
    
    # Keep running
    try:
        await asyncio.Future()
    finally:
        await eb.close()

if __name__ == "__main__":
    asyncio.run(start_worker())
