import asyncio
import json
import logging
from fastapi import WebSocket
from redis.asyncio import Redis

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

class ConnectionManager:
    """Stateless WebSocket manager scaled via Redis Pub/Sub."""
    def __init__(self):
        self.redis = Redis.from_url(settings.redis_url, decode_responses=True)
        # Using a dictionary to hold references to tasks so they don't get garbage collected
        self.pubsub_tasks = {}

    async def connect(self, websocket: WebSocket, session_id: str):
        await websocket.accept()
        logger.info(f"WebSocket Client joined local memory. Subscribing to Redis: interview:{session_id}")
        
        # Subscribe to a unique Redis channel for this interview session
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(f"interview:{session_id}")
        
        async def reader(ws: WebSocket, channel):
            try:
                async for message in channel.listen():
                    if message["type"] == "message":
                        data = json.loads(message["data"])
                        await ws.send_json(data)
            except Exception as e:
                logger.error(f"Redis PubSub listener error for session {session_id}: {e}")
            finally:
                await channel.unsubscribe(f"interview:{session_id}")
                await channel.close()

        # Start background task that reads from Redis and pushes to WS
        task = asyncio.create_task(reader(websocket, pubsub))
        self.pubsub_tasks[session_id] = task

    def disconnect(self, session_id: str):
        if session_id in self.pubsub_tasks:
            self.pubsub_tasks[session_id].cancel()
            del self.pubsub_tasks[session_id]

    async def broadcast(self, session_id: str, message: dict):
        """Publish a message onto the Redis channel. Any connected worker will push it to WS."""
        await self.redis.publish(f"interview:{session_id}", json.dumps(message))

manager = ConnectionManager()
