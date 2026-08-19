import logging
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel

from app.database import get_db_session
from app.models import Tenant, Agent
from app.security import jwt_manager
from app.config import get_settings

router = APIRouter(prefix="/api", tags=["auth"])
logger = logging.getLogger(__name__)
settings = get_settings()


# ============================================================================
# Schemas
# ============================================================================
class LoginRequest(BaseModel):
    tenant_id: str
    email: str
    password: str  # In production, use proper password hashing


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    tenant_id: str
    agent_id: str = None


# ============================================================================
# Endpoints
# ============================================================================

@router.post("/auth/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
):
    """
    Login endpoint for agents.
    
    Returns a JWT token with tenant_id and agent_id claims.
    
    Note: In production, implement proper password hashing with bcrypt.
    This is a simplified version for demo purposes.
    """
    
    # Verify tenant exists
    result = await session.execute(
        select(Tenant).where(Tenant.id == request.tenant_id)
    )
    tenant = result.scalars().first()
    
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid tenant or credentials",
        )
    
    # Find agent by email (no password check in this simple version)
    # In production: hash password with bcrypt and verify
    result = await session.execute(
        select(Agent).where(
            and_(
                Agent.tenant_id == request.tenant_id,
                Agent.email == request.email,
            )
        )
    )
    agent = result.scalars().first()
    
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid tenant or credentials",
        )
    
    # Create JWT token
    token_data = {
        "tenant_id": str(tenant.id),
        "agent_id": str(agent.id),
    }
    
    token = jwt_manager.create_token(
        data=token_data,
        expires_delta=timedelta(hours=24),
    )
    
    logger.info(f"Agent logged in: tenant={tenant.id}, agent={agent.id}")
    
    return LoginResponse(
        access_token=token,
        tenant_id=str(tenant.id),
        agent_id=str(agent.id),
    )


@router.post("/auth/refresh")
async def refresh_token(
    current_user: dict = Depends(lambda: {"tenant_id": None, "agent_id": None}),
    session: AsyncSession = Depends(get_db_session),
):
    """
    Refresh JWT token.
    Requires a valid token in the Authorization header.
    """
    from app.dependencies import get_current_user
    
    current_user = get_current_user()
    
    token_data = {
        "tenant_id": current_user["tenant_id"],
        "agent_id": current_user["agent_id"],
    }
    
    token = jwt_manager.create_token(
        data=token_data,
        expires_delta=timedelta(hours=24),
    )
    
    return {
        "access_token": token,
        "token_type": "bearer",
    }
