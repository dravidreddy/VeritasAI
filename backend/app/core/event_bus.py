import aio_pika
import json
import logging
from typing import Callable, Awaitable

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

class EventBus:
    """Robust Event Bus using RabbitMQ (aio-pika) with DLQ support."""
    
    def __init__(self):
        self.url = getattr(settings, "rabbitmq_url", "amqp://guest:guest@localhost/")
        self.connection = None
        self.channel = None

    async def connect(self):
        if not self.connection or self.connection.is_closed:
            self.connection = await aio_pika.connect_robust(self.url)
            self.channel = await self.connection.channel()
            # Enforce prefetch for worker backpressure
            await self.channel.set_qos(prefetch_count=10)
            logger.info("Connected to RabbitMQ Event Bus")

    async def close(self):
        if self.connection and not self.connection.is_closed:
            await self.connection.close()

    async def publish(self, topic: str, payload: dict):
        if not self.channel:
            await self.connect()
            
        exchange = await self.channel.declare_exchange("pinestack_events", aio_pika.ExchangeType.TOPIC, durable=True)
        message = aio_pika.Message(
            body=json.dumps(payload).encode(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT
        )
        await exchange.publish(message, routing_key=topic)
        logger.info(f"EventBus: Published '{topic}'")

    async def consume(self, topic: str, queue_name: str, callback: Callable[[dict], Awaitable[None]], max_retries: int = 3):
        if not self.channel:
            await self.connect()

        exchange = await self.channel.declare_exchange("pinestack_events", aio_pika.ExchangeType.TOPIC, durable=True)
        
        # Setup Dead Letter Exchange & Queue
        dlx_exchange = await self.channel.declare_exchange("pinestack_dlx", aio_pika.ExchangeType.TOPIC, durable=True)
        dlq_name = f"{queue_name}_dlq"
        dlq = await self.channel.declare_queue(dlq_name, durable=True)
        await dlq.bind(dlx_exchange, routing_key=topic)

        # Primary Queue with DLX configured
        queue = await self.channel.declare_queue(
            queue_name, 
            durable=True,
            arguments={
                "x-dead-letter-exchange": "pinestack_dlx",
                "x-dead-letter-routing-key": topic
            }
        )
        await queue.bind(exchange, routing_key=topic)
        
        async def process_message(message: aio_pika.IncomingMessage):
            async with message.process(requeue=False, reject_on_redelivered=False):
                payload = json.loads(message.body.decode())
                retries = message.headers.get("x-retries", 0) if message.headers else 0
                
                try:
                    await callback(payload)
                except Exception as e:
                    logger.error(f"EventBus Error on '{topic}': {e}")
                    if retries < max_retries:
                        # Re-publish with incremented retry count
                        headers = message.headers or {}
                        headers["x-retries"] = retries + 1
                        re_msg = aio_pika.Message(
                            body=message.body,
                            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                            headers=headers
                        )
                        await exchange.publish(re_msg, routing_key=topic)
                        logger.info(f"EventBus: Requeued '{topic}' (Retry {retries + 1}/{max_retries})")
                    else:
                        logger.error(f"EventBus: Max retries ({max_retries}) exceeded for '{topic}'. Rejecting to DLQ.")
                        # Reject without requeue routes the message to the configured DLX -> DLQ
                        message.reject(requeue=False)

        await queue.consume(process_message)
        logger.info(f"EventBus: Started consuming '{topic}' on queue '{queue_name}'")


# Singleton instance
_event_bus = EventBus()

def get_event_bus() -> EventBus:
    return _event_bus
