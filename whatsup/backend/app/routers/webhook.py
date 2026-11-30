import json
import logging
from typing import Dict, Any
from fastapi import APIRouter, Request, HTTPException, status, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime
import httpx
import redis.asyncio as redis_async

from app.config import get_settings
from app.database import get_db_session
from app.models import Tenant, Conversation, Contact, Message, MessageDirection, MessageStatus
from app.schemas import WebhookPayload, WebhookVerificationRequest
from app.dependencies import get_tenant_from_webhook, validate_webhook_signature, set_tenant_context
from app.security import webhook_validator

settings = get_settings()
router = APIRouter(prefix="/webhook", tags=["webhook"])
logger = logging.getLogger(__name__)


@router.get("")
async def verify_webhook(
    hub_mode: str,
    hub_challenge: str,
    hub_verify_token: str,
    session: AsyncSession = Depends(get_db_session),
) -> str:
    """
    Meta's webhook verification handshake.
    Meta sends a GET request with these parameters to verify the webhook.
    """
    logger.info(f"Webhook verification request: mode={hub_mode}, token={hub_verify_token}")
    
    # Hub mode should be "subscribe"
    if hub_mode != "subscribe":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid hub.mode"
        )
    
    # Check if verify token matches any tenant's token
    result = await session.execute(
        select(Tenant).where(Tenant.webhook_verify_token == hub_verify_token)
    )
    tenant = result.scalars().first()
    
    if not tenant:
        logger.warning(f"Invalid webhook verify token: {hub_verify_token}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid verify token"
        )
    
    logger.info(f"Webhook verified for tenant: {tenant.id}")
    return hub_challenge


@router.post("")
async def handle_webhook(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    """
    Handle incoming messages and status updates from Meta WhatsApp Cloud API.
    
    Flow:
    1. Validate signature
    2. Extract tenant from phone_number_id
    3. Parse payload
    4. Store message/status
    5. Enqueue job to arq for processing
    6. Return 200 immediately (non-blocking)
    """
    
    # Get raw body for signature validation
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")
    
    logger.debug(f"Webhook received: signature={signature[:20]}...")
    
    # Validate signature
    try:
        if not webhook_validator.validate_signature(
            body.decode(),
            signature,
            settings.meta_app_secret,
        ):
            logger.warning("Invalid webhook signature")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid signature"
            )
    except Exception as e:
        logger.error(f"Signature validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signature validation failed"
        )
    
    # Parse payload
    try:
        payload = WebhookPayload(**json.loads(body))
    except Exception as e:
        logger.error(f"Invalid webhook payload: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payload"
        )
    
    # Process each entry
    for entry in payload.entry:
        for change in entry.changes:
            value = change.value
            phone_number_id = value.metadata.get("phone_number_id")
            
            if not phone_number_id:
                logger.warning("Missing phone_number_id in webhook")
                continue
            
            # Get tenant
            try:
                result = await session.execute(
                    select(Tenant).where(Tenant.meta_phone_number_id == phone_number_id)
                )
                tenant = result.scalars().first()
                if not tenant:
                    logger.warning(f"Tenant not found for phone_number_id: {phone_number_id}")
                    continue
                
                # Set tenant context for RLS
                await set_tenant_context(session, str(tenant.id))
                
            except Exception as e:
                logger.error(f"Error getting tenant: {e}")
                continue
            
            # Handle messages
            if value.messages:
                for message_obj in value.messages:
                    try:
                        await handle_inbound_message(
                            session=session,
                            tenant=tenant,
                            message_obj=message_obj,
                            metadata=value.metadata,
                            contacts=value.contacts or [],
                        )
                    except Exception as e:
                        logger.error(f"Error handling inbound message: {e}", exc_info=True)
            
            # Handle status updates
            if value.statuses:
                for status_obj in value.statuses:
                    try:
                        await handle_message_status(
                            session=session,
                            tenant=tenant,
                            status_obj=status_obj,
                        )
                    except Exception as e:
                        logger.error(f"Error handling status update: {e}")
    
    # Return 200 immediately (webhook is non-blocking)
    return JSONResponse(status_code=200, content={"success": True})


async def handle_inbound_message(
    session: AsyncSession,
    tenant: Tenant,
    message_obj: Any,
    metadata: Dict[str, Any],
    contacts: list,
) -> None:
    """
    Process an inbound message:
    1. Find or create contact
    2. Find or create conversation
    3. Store message
    4. Enqueue arq job for AI processing
    """
    
    wa_id = getattr(message_obj, "from_", None) or message_obj.dict().get("from")
    message_id = message_obj.id
    timestamp = int(message_obj.timestamp)
    message_type = message_obj.type.value
    
    # Extract message content
    content = ""
    if message_type == "text" and message_obj.text:
        content = message_obj.text.get("body", "")
    elif message_type == "image" and message_obj.image:
        content = f"[Image] {message_obj.image.get('id', '')}"
    elif message_type == "document" and message_obj.document:
        content = f"[Document] {message_obj.document.get('id', '')}"
    else:
        content = f"[{message_type.upper()}]"
    
    # Get or create contact
    contact_name = None
    if contacts:
        for contact in contacts:
            if contact.wa_id == wa_id:
                contact_name = contact.profile.name
                break
    
    result = await session.execute(
        select(Contact).where(
            (Contact.tenant_id == tenant.id) & (Contact.wa_id == wa_id)
        )
    )
    contact = result.scalars().first()
    
    if not contact:
        contact = Contact(
            tenant_id=tenant.id,
            wa_id=wa_id,
            display_name=contact_name or wa_id,
        )
        session.add(contact)
        await session.flush()
    
    # Get or create conversation
    result = await session.execute(
        select(Conversation).where(
            (Conversation.tenant_id == tenant.id) & 
            (Conversation.contact_id == contact.id)
        )
    )
    conversation = result.scalars().first()
    
    if not conversation:
        conversation = Conversation(
            tenant_id=tenant.id,
            contact_id=contact.id,
            status="ai_handled",
        )
        session.add(conversation)
        await session.flush()
    
    # Create inbound message
    message = Message(
        tenant_id=tenant.id,
        conversation_id=conversation.id,
        direction=MessageDirection.IN,
        message_type=message_type,
        content=content,
        wamid=message_id,
        status=MessageStatus.DELIVERED,
        metadata_json={
            "sender_name": contact_name,
            "raw_timestamp": timestamp,
        },
    )
    session.add(message)
    await session.commit()
    
    logger.info(
        f"Inbound message stored: tenant={tenant.id}, "
        f"conversation={conversation.id}, message={message.id}"
    )
    
    # Enqueue job to arq for processing
    try:
        redis = redis_async.from_url(settings.redis_url)
        
        # Simple job enqueueing (in production, use arq properly)
        job_data = {
            "type": "process_message",
            "tenant_id": str(tenant.id),
            "conversation_id": str(conversation.id),
            "message_id": str(message.id),
        }
        
        await redis.lpush(
            f"arq:queue",
            json.dumps(job_data),
        )
        await redis.aclose()
        
        logger.info(f"Job enqueued for message {message.id}")
    except Exception as e:
        logger.error(f"Error enqueueing job: {e}")


async def handle_message_status(
    session: AsyncSession,
    tenant: Tenant,
    status_obj: Any,
) -> None:
    """
    Process message status updates from Meta.
    Updates the status of an outbound message.
    """
    
    message_id = status_obj.id
    new_status = status_obj.status.value
    
    # Find message by wamid
    result = await session.execute(
        select(Message).where(
            (Message.tenant_id == tenant.id) & (Message.wamid == message_id)
        )
    )
    message = result.scalars().first()
    
    if message:
        message.status = new_status
        await session.commit()
        logger.info(
            f"Message status updated: message={message_id}, status={new_status}"
        )
    else:
        logger.warning(f"Message not found for wamid: {message_id}")
