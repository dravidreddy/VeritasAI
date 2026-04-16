import os
import asyncio
import logging
import urllib.request
import uuid
from beanie import PydanticObjectId

from app.config import get_settings
from app.core.database import init_db
from app.core.event_bus import get_event_bus
from app.models.interview_attempt import InterviewAttempt
from app.services.whisper_service import get_whisper_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("transcription_service")
settings = get_settings()

async def handle_audio_uploaded(payload: dict):
    """
    Consumes 'interview.audio_uploaded' events.
    Downloads S3 audio, runs Whisper, atomic updates DB, and emits 'interview.transcription_done'.
    """
    attempt_id = payload.get("attempt_id")
    response_id = payload.get("response_id")
    interview_id = payload.get("interview_id")
    question_id = payload.get("question_id")
    s3_url = payload.get("s3_url")
    s3_key = payload.get("s3_key")
    
    logger.info(f"Processing audio_uploaded for Attempt {attempt_id}, Response {response_id}")
    
    if not attempt_id or not response_id or not s3_url:
        logger.error("Missing attempt_id, response_id, or s3_url in payload")
        return
        
    work_path = None
    try:
        # 1. Download from S3 locally for Whisper
        audio_dir = os.path.join(settings.audio_storage_path, "tmp_processing")
        os.makedirs(audio_dir, exist_ok=True)
        work_path = os.path.join(audio_dir, f"{uuid.uuid4()}.wav")
        urllib.request.urlretrieve(s3_url, work_path)
        
        # 2. Transcribe Audio
        whisper = get_whisper_service()
        text, confidence, language = await whisper.transcribe_audio(work_path)
        duration = whisper.get_audio_duration(work_path)
        
        # 3. Atomic MongoDB Updates
        # Hardened architecture constraint: Use positional operator '$' to update embedded response
        await InterviewAttempt.find_one(
            {"_id": PydanticObjectId(attempt_id), "responses.response_id": response_id}
        ).update(
            {"$set": {
                "responses.$.transcription": text,
                "responses.$.transcription_confidence": confidence,
                "responses.$.transcription_language": language,
                "responses.$.duration_seconds": int(duration)
            }}
        )
        
        logger.info(f"Successfully transcribed Response {response_id} in Attempt {attempt_id}")
        
        # 4. Emit downstream event
        eb = get_event_bus()
        next_payload = {
            "attempt_id": attempt_id,
            "response_id": response_id,
            "interview_id": interview_id,
            "question_id": question_id,
            "transcription_text": text,
            "duration_seconds": duration
        }
        await eb.publish("interview.transcription_done", next_payload)
        
    except Exception as e:
        logger.error(f"Transcription failed for {response_id}: {e}")
        # Re-raise to trigger DLQ / Retry routing in the EventBus
        raise e
        
    finally:
        if work_path and os.path.exists(work_path):
            os.remove(work_path)

async def start_worker():
    logger.info("Starting Transcription Worker...")
    await init_db()
    eb = get_event_bus()
    await eb.consume(
        topic="interview.audio_uploaded",
        queue_name="q_transcription_service",
        callback=handle_audio_uploaded,
        max_retries=3
    )
    
    # Keep running
    try:
        await asyncio.Future()
    finally:
        await eb.close()

if __name__ == "__main__":
    asyncio.run(start_worker())
