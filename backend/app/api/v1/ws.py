import asyncio
import logging
import uuid
import os
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from beanie import PydanticObjectId
from app.models.interview_attempt import InterviewAttempt
from app.core.dependencies import get_current_attempt
from app.config import get_settings
from app.core.redis_ws import manager

router = APIRouter(prefix="/ws", tags=["websockets"])
logger = logging.getLogger(__name__)
settings = get_settings()

@router.websocket("/interview/{session_token}")
async def interview_websocket(websocket: WebSocket, session_token: str):
    """
    WebSocket endpoint for real-time audio streaming.
    Receives audio chunks from the frontend, buffers them, and periodically
    flushes them to the background Whisper transcription pipeline.
    """
    await websocket.accept()
    
    # Authenticate Session
    attempt = await InterviewAttempt.get_by_token(session_token)
    
    if not attempt or attempt.status not in ["pending", "active"]:
        await websocket.send_json({"error": "Invalid or inactive session"})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
        
    session_id = str(attempt.id)
    logger.info(f"WebSocket connected for attempt: {session_id}")
    
    await manager.connect(websocket, session_id)
    
    try:
        while True:
            # We strictly serve UX state / heartbeat here.
            message = await websocket.receive_text()
            if message == "ping":
                await websocket.send_text("pong")
            elif message == "stop_recording":
                # Used by UI to confirm recording stop event reached backend
                await manager.broadcast(session_id, {"status": "recording_stopped"})

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session: {session_id}")
        
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        try:
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        except:
            pass
        
    finally:
        manager.disconnect(session_id)
        logger.info(f"WebSocket closed for {session_id}")
