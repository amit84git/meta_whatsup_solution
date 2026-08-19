import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel

from app.database import get_db_session
from app.models import Agent
from app.dependencies import get_current_user, set_tenant_context

router = APIRouter(prefix="/api", tags=["agents"])
logger = logging.getLogger(__name__)


# ============================================================================
# Schemas
# ============================================================================
class AgentCreateRequest(BaseModel):
    name: str
    email: str


class AgentUpdateRequest(BaseModel):
    is_available: bool = None
    name: str = None
    email: str = None


class AgentSchema(BaseModel):
    id: str
    name: str
    email: str
    is_available: bool

    class Config:
        from_attributes = True


# ============================================================================
# Endpoints
# ============================================================================

@router.get("/agents", response_model=List[AgentSchema])
async def list_agents(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    available_only: bool = Query(False),
):
    """
    List agents for the current tenant.
    Optionally filter to show only available agents.
    """
    tenant_id = current_user["tenant_id"]
    
    # Set tenant context
    await set_tenant_context(session, tenant_id)
    
    query = select(Agent).where(Agent.tenant_id == tenant_id)
    
    if available_only:
        query = query.where(Agent.is_available == True)
    
    result = await session.execute(query)
    agents = result.scalars().all()
    
    return [
        AgentSchema(
            id=str(agent.id),
            name=agent.name,
            email=agent.email,
            is_available=agent.is_available,
        )
        for agent in agents
    ]


@router.post("/agents", response_model=AgentSchema)
async def create_agent(
    request: AgentCreateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Create a new agent for the current tenant"""
    tenant_id = current_user["tenant_id"]
    
    await set_tenant_context(session, tenant_id)
    
    # Check if email already exists for this tenant
    result = await session.execute(
        select(Agent).where(
            and_(
                Agent.tenant_id == tenant_id,
                Agent.email == request.email,
            )
        )
    )
    
    if result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Agent with this email already exists",
        )
    
    agent = Agent(
        tenant_id=tenant_id,
        name=request.name,
        email=request.email,
        is_available=True,
    )
    session.add(agent)
    await session.commit()
    
    return AgentSchema(
        id=str(agent.id),
        name=agent.name,
        email=agent.email,
        is_available=agent.is_available,
    )


@router.get("/agents/{agent_id}", response_model=AgentSchema)
async def get_agent(
    agent_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get details of a specific agent"""
    tenant_id = current_user["tenant_id"]
    
    await set_tenant_context(session, tenant_id)
    
    result = await session.execute(
        select(Agent).where(
            and_(
                Agent.id == agent_id,
                Agent.tenant_id == tenant_id,
            )
        )
    )
    agent = result.scalars().first()
    
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return AgentSchema(
        id=str(agent.id),
        name=agent.name,
        email=agent.email,
        is_available=agent.is_available,
    )


@router.patch("/agents/{agent_id}", response_model=AgentSchema)
async def update_agent(
    agent_id: str,
    request: AgentUpdateRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Update agent details or availability"""
    tenant_id = current_user["tenant_id"]
    
    await set_tenant_context(session, tenant_id)
    
    result = await session.execute(
        select(Agent).where(
            and_(
                Agent.id == agent_id,
                Agent.tenant_id == tenant_id,
            )
        )
    )
    agent = result.scalars().first()
    
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    # Update fields
    if request.is_available is not None:
        agent.is_available = request.is_available
    
    if request.name:
        agent.name = request.name
    
    if request.email:
        agent.email = request.email
    
    await session.commit()
    
    return AgentSchema(
        id=str(agent.id),
        name=agent.name,
        email=agent.email,
        is_available=agent.is_available,
    )


@router.delete("/agents/{agent_id}")
async def delete_agent(
    agent_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Delete an agent"""
    tenant_id = current_user["tenant_id"]
    
    await set_tenant_context(session, tenant_id)
    
    result = await session.execute(
        select(Agent).where(
            and_(
                Agent.id == agent_id,
                Agent.tenant_id == tenant_id,
            )
        )
    )
    agent = result.scalars().first()
    
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    await session.delete(agent)
    await session.commit()
    
    return {"success": True, "deleted_agent_id": str(agent_id)}
