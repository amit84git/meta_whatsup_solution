import logging
import json
from typing import Optional
from datetime import datetime
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, func
import aioredis

from app.config import get_settings
from app.models import (
    Conversation, Message, MessageEmbedding, MessageDirection,
    MessageStatus, ConversationStatus, Tenant, Contact, Agent
)
from app.database import Base
from app.security import encryption_manager

settings = get_settings()
logger = logging.getLogger(__name__)

# Setup database connection for worker
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
)
async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_ai_response(
    message_content: str,
    conversation_history: list,
    rag_context: list,
    llm_api_url: str = settings.llm_api_url,
) -> dict:
    """
    Call Gemma 3 via llama-server to generate a response.
    Returns: {"content": "reply", "confidence": 0.85}
    """
    
    # Build context
    system_prompt = """You are a helpful customer service assistant for a business. 
Be concise, professional, and helpful. If you don't know something, offer to escalate to a human agent."""
    
    context_text = "\n".join([
        f"- {msg}" for msg in rag_context[:5]  # Top 5 similar messages
    ])
    
    if context_text:
        system_prompt += f"\n\nPrevious similar conversations:\n{context_text}"
    
    # Build messages for OpenAI-compatible API
    messages = [
        {"role": "system", "content": system_prompt},
    ]
    
    # Add conversation history
    for msg in conversation_history[-5:]:  # Last 5 messages
        messages.append({
            "role": "assistant" if msg.get("direction") == "out" else "user",
            "content": msg.get("content", ""),
        })
    
    # Add current message
    messages.append({
        "role": "user",
        "content": message_content,
    })
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{llm_api_url}/v1/chat/completions",
                json={
                    "model": "gemma-3-4b-it",
                    "messages": messages,
                    "temperature": 0.7,
                    "top_p": 0.9,
                    "max_tokens": 256,
                },
            )
            
            if response.status_code == 200:
                result = response.json()
                content = result["choices"][0]["message"]["content"]
                # Simple confidence based on token likelihood (placeholder)
                confidence = 0.8
                return {"content": content, "confidence": confidence}
            else:
                logger.error(f"LLM API error: {response.status_code}")
                return {"content": "", "confidence": 0.0}
    except Exception as e:
        logger.error(f"Error calling LLM: {e}")
        return {"content": "", "confidence": 0.0}


async def get_message_embedding(
    text: str,
    embed_api_url: str = settings.embed_api_url,
) -> Optional[list]:
    """
    Get embedding vector for a message using bge-m3.
    Returns a 1024-dimensional vector.
    """
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{embed_api_url}/embedding",
                json={"input": text},
            )
            
            if response.status_code == 200:
                result = response.json()
                # Assuming llama-server returns embeddings in a certain format
                embedding = result.get("data", [{}])[0].get("embedding")
                return embedding
            else:
                logger.error(f"Embedding API error: {response.status_code}")
                return None
    except Exception as e:
        logger.error(f"Error getting embedding: {e}")
        return None


async def get_rag_context(
    session: AsyncSession,
    tenant_id: str,
    conversation_id: str,
    embedding: list,
    top_k: int = 5,
) -> list:
    """
    Perform similarity search on message embeddings using pgvector.
    Returns top-k similar messages for RAG context.
    """
    
    from pgvector.sqlalchemy import Vector
    
    try:
        # Query for top-k similar messages in this tenant
        query = select(Message, func.max(MessageEmbedding.embedding).label("embedding")).join(
            MessageEmbedding,
            Message.id == MessageEmbedding.message_id
        ).where(
            (MessageEmbedding.tenant_id == tenant_id) &
            (Message.conversation_id != conversation_id)
        ).order_by(
            # This is a simplified version; proper pgvector similarity search would use <-> operator
            func.l2_distance(MessageEmbedding.embedding, embedding)
        ).limit(top_k)
        
        result = await session.execute(query)
        similar_messages = result.scalars().all()
        
        return [msg.content for msg in similar_messages if msg]
    except Exception as e:
        logger.warning(f"RAG context query failed: {e}")
        return []


async def should_escalate(
    message_content: str,
    ai_response: dict,
    conversation: Conversation,
) -> bool:
    """
    Determine if a message should be escalated to a human agent.
    
    Rules:
    - If AI confidence < threshold
    - If message contains request for human/manager
    - If negative sentiment detected
    """
    
    # Check confidence threshold
    if ai_response.get("confidence", 0) < settings.ai_confidence_threshold:
        logger.info(f"Escalating due to low confidence: {ai_response.get('confidence')}")
        return True
    
    # Check for escalation keywords
    escalation_keywords = [
        "speak to", "talk to", "agent", "manager", "manager", "supervisor",
        "human", "person", "representative", "urgent", "important"
    ]
    
    message_lower = message_content.lower()
    if any(keyword in message_lower for keyword in escalation_keywords):
        logger.info(f"Escalating due to escalation keyword")
        return True
    
    # Simple sentiment check (placeholder)
    negative_words = ["angry", "frustrated", "upset", "terrible", "horrible", "awful"]
    if any(word in message_lower for word in negative_words):
        logger.info(f"Escalating due to negative sentiment")
        return True
    
    return False


async def send_message_via_meta(
    tenant: Tenant,
    wa_id: str,
    content: str,
    message_type: str = "text",
) -> dict:
    """
    Send a message via Meta WhatsApp Cloud API.
    Returns: {"success": bool, "wamid": str, "error": str}
    """
    
    # Decrypt tenant's access token
    try:
        access_token = encryption_manager.decrypt(tenant.access_token_encrypted)
    except Exception as e:
        logger.error(f"Error decrypting token: {e}")
        return {"success": False, "error": "Token decryption failed"}
    
    # Prepare API request
    url = f"https://graph.facebook.com/v23.0/{tenant.meta_phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    
    if message_type == "text":
        payload = {
            "messaging_product": "whatsapp",
            "to": wa_id,
            "type": "text",
            "text": {"body": content},
        }
    else:
        # Add support for other types (image, document, etc.)
        payload = {
            "messaging_product": "whatsapp",
            "to": wa_id,
            "type": message_type,
        }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=30)
            
            if response.status_code in (200, 201):
                result = response.json()
                return {
                    "success": True,
                    "wamid": result.get("messages", [{}])[0].get("id"),
                }
            else:
                logger.error(f"Meta API error: {response.status_code} - {response.text}")
                return {"success": False, "error": response.text}
    except Exception as e:
        logger.error(f"Error sending message to Meta: {e}")
        return {"success": False, "error": str(e)}


async def process_message_job(
    tenant_id: str,
    conversation_id: str,
    message_id: str,
) -> None:
    """
    Main job processor for handling inbound messages.
    
    Flow:
    1. Fetch conversation and message from DB
    2. Get embedding for message
    3. Fetch RAG context
    4. Call AI to generate response
    5. Decide: escalate or auto-send
    6. If escalate: publish to Redis pub/sub
    7. If auto-send: send via Meta API
    """
    
    logger.info(f"Processing message: tenant={tenant_id}, conversation={conversation_id}, message={message_id}")
    
    async with async_session_maker() as session:
        try:
            # Set tenant context
            connection = await session.connection()
            await connection.exec_driver_sql(f"SET app.tenant_id = '{tenant_id}'")
            
            # Fetch message and conversation
            result = await session.execute(
                select(Message).where(Message.id == message_id)
            )
            message = result.scalars().first()
            
            result = await session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
            conversation = result.scalars().first()
            
            result = await session.execute(
                select(Tenant).where(Tenant.id == tenant_id)
            )
            tenant = result.scalars().first()
            
            if not (message and conversation and tenant):
                logger.error(f"Message, conversation, or tenant not found")
                return
            
            # Get embedding for the inbound message
            embedding = await get_message_embedding(message.content)
            
            if embedding:
                # Store embedding
                msg_embedding = MessageEmbedding(
                    tenant_id=tenant_id,
                    message_id=message_id,
                    embedding=embedding,
                )
                session.add(msg_embedding)
                await session.commit()
                
                # Get RAG context
                rag_context = await get_rag_context(
                    session=session,
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    embedding=embedding,
                    top_k=settings.rag_top_k,
                )
            else:
                rag_context = []
            
            # Fetch conversation history
            result = await session.execute(
                select(Message).where(
                    Message.conversation_id == conversation_id
                ).order_by(Message.created_at)
            )
            conversation_messages = result.scalars().all()
            
            history = [
                {
                    "direction": msg.direction.value,
                    "content": msg.content,
                    "created_at": msg.created_at.isoformat(),
                }
                for msg in conversation_messages[:-1]  # Exclude current message
            ]
            
            # Get AI response
            ai_response = await get_ai_response(
                message_content=message.content,
                conversation_history=history,
                rag_context=rag_context,
            )
            
            logger.info(f"AI response generated: confidence={ai_response.get('confidence')}")
            
            # Decide: escalate or auto-send?
            if await should_escalate(message.content, ai_response, conversation):
                logger.info(f"Escalating conversation to human agent")
                
                # Update conversation status
                conversation.status = ConversationStatus.ESCALATED
                await session.commit()
                
                # Publish to Redis pub/sub for agent dashboard
                try:
                    redis = await aioredis.from_url(settings.redis_url)
                    event = {
                        "type": "escalation",
                        "tenant_id": str(tenant_id),
                        "conversation_id": str(conversation_id),
                        "message_id": str(message_id),
                        "customer_message": message.content,
                        "timestamp": datetime.utcnow().isoformat(),
                    }
                    await redis.publish(
                        f"tenant:{tenant_id}:escalations",
                        json.dumps(event),
                    )
                    await redis.close()
                except Exception as e:
                    logger.error(f"Error publishing escalation: {e}")
            else:
                # Auto-send AI response
                if ai_response.get("content"):
                    logger.info(f"Auto-sending AI response")
                    
                    # Fetch contact to get WhatsApp ID
                    result = await session.execute(
                        select(Contact).where(Contact.id == conversation.contact_id)
                    )
                    contact = result.scalars().first()
                    
                    # Send via Meta API
                    send_result = await send_message_via_meta(
                        tenant=tenant,
                        wa_id=contact.wa_id,
                        content=ai_response["content"],
                    )
                    
                    if send_result["success"]:
                        # Store outbound message
                        outbound_msg = Message(
                            tenant_id=tenant_id,
                            conversation_id=conversation_id,
                            direction=MessageDirection.OUT,
                            message_type="text",
                            content=ai_response["content"],
                            wamid=send_result.get("wamid"),
                            status=MessageStatus.SENT,
                            metadata={"ai_generated": True, "confidence": ai_response.get("confidence")},
                        )
                        session.add(outbound_msg)
                        await session.commit()
                        
                        logger.info(f"Outbound message sent: wamid={send_result.get('wamid')}")
                    else:
                        logger.error(f"Error sending message: {send_result.get('error')}")
                else:
                    logger.warning(f"AI generated empty response")
        
        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)


# For arq, we need a WorkerSettings class
class WorkerSettings:
    """Configuration for arq worker"""
    
    functions = [process_message_job]
    redis_settings = None  # Will be configured via environment
