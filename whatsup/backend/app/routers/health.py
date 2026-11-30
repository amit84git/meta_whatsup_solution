import logging
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import httpx
import redis.asyncio as redis_async

from app.config import get_settings
from app.database import get_db_session
from app.schemas import HealthCheckResponse

settings = get_settings()
router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/healthz")
async def health_check(session: AsyncSession = Depends(get_db_session)) -> HealthCheckResponse:
    """
    Health check endpoint that verifies:
    - Database connectivity
    - Redis connectivity
    - LLM service (Qwen3 0.6B)
    - Embedding service (Nomic Embed Text)
    """
    
    health_status = {
        "status": "ok",
        "database": "error",
        "redis": "error",
        "llm": "error",
        "embeddings": "error",
    }
    
    # Check database
    try:
        result = await session.execute(text("SELECT 1"))
        result.scalars().first()
        health_status["database"] = "ok"
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        health_status["database"] = f"error: {str(e)[:50]}"
    
    # Check Redis
    try:
        redis = redis_async.from_url(settings.redis_url)
        await redis.ping()
        await redis.aclose()
        health_status["redis"] = "ok"
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        health_status["redis"] = f"error: {str(e)[:50]}"
    
    # Check LLM (Qwen3 0.6B)
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{settings.llm_api_url}/health",
                timeout=5,
            )
            if response.status_code == 200:
                health_status["llm"] = "ok"
            else:
                health_status["llm"] = f"error: {response.status_code}"
    except Exception as e:
        logger.error(f"LLM health check failed: {e}")
        health_status["llm"] = f"error: {str(e)[:50]}"
    
    # Check Embeddings (Nomic Embed Text)
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{settings.embed_api_url}/health",
                timeout=5,
            )
            if response.status_code == 200:
                health_status["embeddings"] = "ok"
            else:
                health_status["embeddings"] = f"error: {response.status_code}"
    except Exception as e:
        logger.error(f"Embeddings health check failed: {e}")
        health_status["embeddings"] = f"error: {str(e)[:50]}"
    
    # Overall status
    if any(v != "ok" for k, v in health_status.items() if k != "status"):
        health_status["status"] = "degraded"
    
    return HealthCheckResponse(**health_status)
