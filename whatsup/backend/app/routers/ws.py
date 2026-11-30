import logging
import json
from typing import Set, Dict, List
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as redis_async

from app.config import get_settings
from app.database import get_db_session
from app.dependencies import get_current_user
from app.security import jwt_manager

settings = get_settings()
router = APIRouter(tags=["websocket"])
logger = logging.getLogger(__name__)

# Keep track of active WebSocket connections per tenant
active_connections: Dict[str, Set[WebSocket]] = {}


class ConnectionManager:
    """Manage WebSocket connections per tenant"""
    
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
    
    def get_tenant_connections(self, tenant_id: str) -> List[WebSocket]:
        """Get all active connections for a tenant"""
        return self.active_connections.get(str(tenant_id), [])
    
    async def connect(self, tenant_id: str, websocket: WebSocket):
        """Add a new connection"""
        await websocket.accept()
        tenant_key = str(tenant_id)
        if tenant_key not in self.active_connections:
            self.active_connections[tenant_key] = []
        self.active_connections[tenant_key].append(websocket)
        logger.info(f"WebSocket connected for tenant {tenant_key}")
    
    async def disconnect(self, tenant_id: str, websocket: WebSocket):
        """Remove a connection"""
        tenant_key = str(tenant_id)
        if tenant_key in self.active_connections:
            self.active_connections[tenant_key].remove(websocket)
            if not self.active_connections[tenant_key]:
                del self.active_connections[tenant_key]
        logger.info(f"WebSocket disconnected for tenant {tenant_key}")
    
    async def broadcast_to_tenant(self, tenant_id: str, message: dict):
        """Send message to all connections for a tenant"""
        tenant_key = str(tenant_id)
        connections = self.active_connections.get(tenant_key, [])
        
        disconnected = []
        for connection in connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error sending to WebSocket: {e}")
                disconnected.append(connection)
        
        # Clean up disconnected connections
        for conn in disconnected:
            await self.disconnect(tenant_id, conn)


# Global connection manager
manager = ConnectionManager()


@router.websocket("/ws/{tenant_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    tenant_id: str,
    token: str = None,
):
    """
    WebSocket endpoint for real-time dashboard updates.
    
    Clients must provide a valid JWT token via query parameter: ?token=<jwt>
    
    Broadcasts:
    - New message events
    - Escalation events
    - Conversation status changes
    """
    
    # Extract and validate token
    if not token:
        await websocket.close(code=1008, reason="Missing token")
        return
    
    try:
        payload = jwt_manager.decode_token(token)
        token_tenant_id = payload.get("tenant_id")
        
        if str(token_tenant_id) != str(tenant_id):
            await websocket.close(code=1008, reason="Token tenant mismatch")
            return
    except Exception as e:
        logger.warning(f"Invalid WebSocket token: {e}")
        await websocket.close(code=1008, reason="Invalid token")
        return
    
    # Accept connection
    await manager.connect(tenant_id, websocket)
    
    redis = None
    pubsub = None
    try:
        # Subscribe to Redis pub/sub for this tenant
        redis = redis_async.from_url(settings.redis_url)
        pubsub = redis.pubsub()
        
        # Subscribe to tenant-specific channels
        await pubsub.subscribe(
            f"tenant:{tenant_id}:messages",
            f"tenant:{tenant_id}:escalations",
            f"tenant:{tenant_id}:conversations",
        )
        
        # Listen for messages from Redis and WebSocket
        while True:
            # Get message from Redis pub/sub
            message = await pubsub.get_message()
            
            if message:
                try:
                    data = json.loads(message.get("data", "{}"))
                    await manager.broadcast_to_tenant(tenant_id, data)
                except Exception as e:
                    logger.error(f"Error processing Redis message: {e}")
            
            # Check for client messages (ping/pong or custom commands)
            try:
                data = await asyncio.wait_for(
                    websocket.receive_json(),
                    timeout=1.0,
                )
                
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
                
            except asyncio.TimeoutError:
                # No message received, continue listening to Redis
                continue
            except Exception as e:
                logger.error(f"WebSocket receive error: {e}")
                break
        
    except WebSocketDisconnect:
        await manager.disconnect(tenant_id, websocket)
        logger.info(f"WebSocket disconnected for tenant {tenant_id}")
    
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
        await manager.disconnect(tenant_id, websocket)
    finally:
        if pubsub is not None:
            await pubsub.aclose()
        if redis is not None:
            await redis.aclose()


async def notify_new_message(
    tenant_id: str,
    conversation_id: str,
    message_id: str,
    content: str,
    direction: str,
):
    """
    Notify all connected clients of a new message.
    Called by the worker when a message is processed.
    """
    try:
        redis = redis_async.from_url(settings.redis_url)
        event = {
            "type": "message",
            "tenant_id": str(tenant_id),
            "conversation_id": str(conversation_id),
            "message_id": str(message_id),
            "content": content,
            "direction": direction,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        await redis.publish(
            f"tenant:{tenant_id}:messages",
            json.dumps(event),
        )
        await redis.aclose()
    except Exception as e:
        logger.error(f"Error notifying message: {e}")


async def notify_conversation_update(
    tenant_id: str,
    conversation_id: str,
    status: str,
):
    """
    Notify all connected clients of a conversation status change.
    """
    try:
        redis = redis_async.from_url(settings.redis_url)
        event = {
            "type": "conversation_update",
            "tenant_id": str(tenant_id),
            "conversation_id": str(conversation_id),
            "status": status,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        await redis.publish(
            f"tenant:{tenant_id}:conversations",
            json.dumps(event),
        )
        await redis.aclose()
    except Exception as e:
        logger.error(f"Error notifying conversation update: {e}")


async def notify_escalation(
    tenant_id: str,
    conversation_id: str,
    message_id: str,
    customer_message: str,
):
    """
    Notify all connected agents of a conversation escalation.
    """
    try:
        redis = redis_async.from_url(settings.redis_url)
        event = {
            "type": "escalation",
            "tenant_id": str(tenant_id),
            "conversation_id": str(conversation_id),
            "message_id": str(message_id),
            "customer_message": customer_message,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        await redis.publish(
            f"tenant:{tenant_id}:escalations",
            json.dumps(event),
        )
        await redis.aclose()
    except Exception as e:
        logger.error(f"Error notifying escalation: {e}")


# Import at the end to avoid circular imports
import asyncio
from datetime import datetime
