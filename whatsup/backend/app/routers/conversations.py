import logging
from typing import List, Optional
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, and_
from pydantic import BaseModel

from app.database import get_db_session
from app.models import Conversation, Contact, Message, Agent, ConversationStatus
from app.dependencies import get_current_user, set_tenant_context
from app.security import jwt_manager
from app.schemas import SendMessageRequest, SendMessageResponse, ConversationStatusUpdate

router = APIRouter(prefix="/api", tags=["conversations"])
logger = logging.getLogger(__name__)


# ============================================================================
# Schemas
# ============================================================================
class ContactSchema(BaseModel):
    id: str
    wa_id: str
    display_name: str

    class Config:
        from_attributes = True


class MessageSchema(BaseModel):
    id: str
    direction: str
    message_type: str
    content: str
    status: str
    created_at: str

    class Config:
        from_attributes = True


class AgentSchema(BaseModel):
    id: str
    name: str
    email: str
    is_available: bool

    class Config:
        from_attributes = True


class ConversationSchema(BaseModel):
    id: str
    contact: ContactSchema
    status: str
    assigned_agent: Optional[AgentSchema] = None
    message_count: int
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class ConversationDetailSchema(ConversationSchema):
    messages: List[MessageSchema]


# ============================================================================
# Endpoints
# ============================================================================

@router.get("/conversations", response_model=List[ConversationSchema])
async def list_conversations(
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    status_filter: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """
    List conversations for the current tenant.
    Optionally filter by status or assigned agent.
    """
    tenant_id = current_user["tenant_id"]
    agent = current_user.get("agent_id")
    
    # Set tenant context for RLS
    await set_tenant_context(session, tenant_id)
    
    # Build query
    query = select(Conversation).where(Conversation.tenant_id == tenant_id)
    
    if status_filter:
        query = query.where(Conversation.status == status_filter)
    
    if agent_id or agent:
        # If agent_id is provided, filter by it; otherwise use agent from token
        filter_agent_id = agent_id or agent
        if filter_agent_id:
            query = query.where(Conversation.assigned_agent_id == filter_agent_id)
    
    query = query.order_by(desc(Conversation.updated_at)).offset(offset).limit(limit)
    
    result = await session.execute(query)
    conversations = result.scalars().all()
    
    # Build response with message counts
    response = []
    for conv in conversations:
        # Count messages
        msg_result = await session.execute(
            select(Message).where(Message.conversation_id == conv.id)
        )
        messages = msg_result.scalars().all()
        
        response.append(ConversationSchema(
            id=str(conv.id),
            contact=ContactSchema(
                id=str(conv.contact.id),
                wa_id=conv.contact.wa_id,
                display_name=conv.contact.display_name or conv.contact.wa_id,
            ),
            status=conv.status.value,
            assigned_agent=AgentSchema(
                id=str(conv.assigned_agent.id),
                name=conv.assigned_agent.name,
                email=conv.assigned_agent.email,
                is_available=conv.assigned_agent.is_available,
            ) if conv.assigned_agent else None,
            message_count=len(messages),
            created_at=conv.created_at.isoformat(),
            updated_at=conv.updated_at.isoformat(),
        ))
    
    return response


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailSchema)
async def get_conversation(
    conversation_id: str,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get conversation details with message thread"""
    tenant_id = current_user["tenant_id"]
    
    # Set tenant context
    await set_tenant_context(session, tenant_id)
    
    result = await session.execute(
        select(Conversation).where(
            and_(
                Conversation.id == conversation_id,
                Conversation.tenant_id == tenant_id,
            )
        )
    )
    conversation = result.scalars().first()
    
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    # Get messages
    msg_result = await session.execute(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at)
    )
    messages = msg_result.scalars().all()
    
    return ConversationDetailSchema(
        id=str(conversation.id),
        contact=ContactSchema(
            id=str(conversation.contact.id),
            wa_id=conversation.contact.wa_id,
            display_name=conversation.contact.display_name or conversation.contact.wa_id,
        ),
        status=conversation.status.value,
        assigned_agent=AgentSchema(
            id=str(conversation.assigned_agent.id),
            name=conversation.assigned_agent.name,
            email=conversation.assigned_agent.email,
            is_available=conversation.assigned_agent.is_available,
        ) if conversation.assigned_agent else None,
        message_count=len(messages),
        messages=[
            MessageSchema(
                id=str(msg.id),
                direction=msg.direction.value,
                message_type=msg.message_type,
                content=msg.content,
                status=msg.status.value,
                created_at=msg.created_at.isoformat(),
            )
            for msg in messages
        ],
        created_at=conversation.created_at.isoformat(),
        updated_at=conversation.updated_at.isoformat(),
    )


@router.patch("/conversations/{conversation_id}", response_model=dict)
async def update_conversation(
    conversation_id: str,
    update: ConversationStatusUpdate,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Update conversation status (mark resolved/closed, assign agent, etc.)"""
    tenant_id = current_user["tenant_id"]
    
    await set_tenant_context(session, tenant_id)
    
    result = await session.execute(
        select(Conversation).where(
            and_(
                Conversation.id == conversation_id,
                Conversation.tenant_id == tenant_id,
            )
        )
    )
    conversation = result.scalars().first()
    
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    # Update status
    if update.status:
        conversation.status = ConversationStatus(update.status)
    
    if update.notes:
        if not conversation.metadata_json:
            conversation.metadata_json = {}
        conversation.metadata_json["notes"] = update.notes
    
    await session.commit()
    
    return {"success": True, "conversation_id": str(conversation.id)}


@router.post("/conversations/{conversation_id}/messages", response_model=SendMessageResponse)
async def send_message(
    conversation_id: str,
    request: SendMessageRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Send a manual message (agent override)"""
    from app.security import encryption_manager
    from worker.tasks import send_message_via_meta
    
    tenant_id = current_user["tenant_id"]
    
    await set_tenant_context(session, tenant_id)
    
    # Get conversation
    result = await session.execute(
        select(Conversation).where(
            and_(
                Conversation.id == conversation_id,
                Conversation.tenant_id == tenant_id,
            )
        )
    )
    conversation = result.scalars().first()
    
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    # Get tenant
    from app.models import Tenant
    result = await session.execute(
        select(Tenant).where(Tenant.id == tenant_id)
    )
    tenant = result.scalars().first()
    
    # Get contact
    result = await session.execute(
        select(Contact).where(Contact.id == conversation.contact_id)
    )
    contact = result.scalars().first()
    
    # Send via Meta API
    send_result = await send_message_via_meta(
        tenant=tenant,
        wa_id=contact.wa_id,
        content=request.content,
        message_type=request.message_type,
    )
    
    if send_result["success"]:
        # Store message
        from app.models import MessageDirection, MessageStatus
        message = Message(
            tenant_id=tenant_id,
            conversation_id=conversation_id,
            direction=MessageDirection.OUT,
            message_type=request.message_type,
            content=request.content,
            wamid=send_result.get("wamid"),
            status=MessageStatus.SENT,
            metadata_json={"sent_by_agent": str(current_user.get("agent_id"))},
        )
        session.add(message)
        await session.commit()
        
        return SendMessageResponse(
            message_id=str(message.id),
            status="sent",
            wamid=send_result.get("wamid"),
        )
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to send message: {send_result.get('error')}",
        )
