"""
AI Interview System - Unified FastAPI Gateway
"""
from contextlib import asynccontextmanager
from typing import Dict, Any
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

from app.config import get_settings
from app.core.database import init_db, close_db
from app.core.event_bus import get_event_bus
from app.core.redis_ws import manager

# Import routers
from app.api.v1 import (
    admin, 
    admin_auth, 
    hr_interview, 
    hr_auth, 
    technical_interview, 
    tech_auth,
    ws
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    logger.info("Starting AI Interview System Gateway...")
    await init_db()
    logger.info("Database connected successfully")
    
    # Bridge RabbitMQ -> Redis Pub/Sub WebSockets
    eb = get_event_bus()
    
    async def bridge_evaluation_feedback(payload: dict):
        # We bounce the payload to the specific interview Redis channel
        # where the WebSocket node handles delivery to the client
        session_id = payload.get("interview_id")
        if session_id:
            await manager.broadcast(session_id, {
                "type": "evaluation_done",
                "question_id": payload.get("question_id"),
                "answer_id": payload.get("answer_id"),
                "ai_score": payload.get("ai_score"),
                "ai_feedback": payload.get("ai_feedback")
            })
            logger.info(f"Bridged evaluation_done to WebSocket via Redis for session {session_id}")

    await eb.consume(
        topic="interview.evaluation_done",
        queue_name="q_gateway_ws_feedback",
        callback=bridge_evaluation_feedback,
        max_retries=3
    )
    
    yield
    logger.info("Shutting down AI Interview System Gateway...")
    await eb.close()
    await close_db()
    logger.info("Database connection closed")

# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Unified API Gateway for ATS Admin, HR, and Tech Interviews",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Mount Routers ---

# Admin Module
app.include_router(admin_auth.router, prefix="/api/v1/admin/auth", tags=["Admin Auth"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["Admin API"])

# HR Module
app.include_router(hr_auth.router, prefix="/api/v1/hr/auth", tags=["HR Auth"])
app.include_router(hr_interview.router, prefix="/api/v1/hr/interview", tags=["HR Interview"])

# Tech Module
app.include_router(tech_auth.router, prefix="/api/v1/tech/auth", tags=["Tech Auth"])
app.include_router(technical_interview.router, prefix="/api/v1/tech/interview", tags=["Tech Interview"])

# WebSockets
app.include_router(ws.router, prefix="/api/v1", tags=["WebSockets"])


@app.get("/", tags=["Health"])
async def root() -> Dict[str, Any]:
    return {"status": "healthy", "service": "Unified Gateway", "version": "2.0.0"}

@app.get("/health", tags=["Health"])
async def health_check() -> Dict[str, Any]:
    from app.core.database import client
    from fastapi import HTTPException
    
    try:
        # Actively ping Atlas cluster to verify connection
        if client:
            await client.admin.command('ping')
            db_status = "connected"
        else:
            raise Exception("MongoDB client not initialized")
    except Exception as e:
        logger.error(f"MongoDB ping failed: {e}")
        raise HTTPException(status_code=503, detail="Database disconnected")
        
    return {
        "status": "healthy",
        "database": db_status,
        "environment": settings.app_env
    }
