import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import webhook, health, conversations, agents, auth, ws

settings = get_settings()

# Setup logging
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup/shutdown events.
    """
    logger.info(f"Starting {settings.app_name} in {settings.environment} mode")
    
    # Startup
    try:
        # Run Alembic migrations if auto_migrate is enabled
        if settings.auto_migrate:
            logger.info("Running database migrations...")
            from alembic.config import Config
            from alembic import command
            alembic_cfg = Config("alembic/alembic.ini")
            command.upgrade(alembic_cfg, "head")
            logger.info("Migrations completed")
    except Exception as e:
        logger.error(f"Migration error: {e}")
    
    yield
    
    # Shutdown
    logger.info(f"Shutting down {settings.app_name}")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Multi-tenant WhatsApp Customer Messaging Platform",
    version="0.1.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Include routers
app.include_router(webhook.router)
app.include_router(health.router)
app.include_router(conversations.router)
app.include_router(agents.router)
app.include_router(auth.router)
app.include_router(ws.router)


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "app": settings.app_name,
        "version": "0.1.0",
        "environment": settings.environment,
        "docs": "/docs",
        "health": "/healthz",
    }


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        app,
        host=settings.uvicorn_host,
        port=settings.uvicorn_port,
        log_level=settings.log_level.lower(),
    )
