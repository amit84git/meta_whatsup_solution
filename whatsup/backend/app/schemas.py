from typing import Optional, Any, List, Dict
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


# ============================================================================
# Webhook Request/Response Schemas
# ============================================================================
class WebhookMessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    DOCUMENT = "document"
    AUDIO = "audio"
    VIDEO = "video"


class WebhookStatus(str, Enum):
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


class WebhookMessageObject(BaseModel):
    """WhatsApp message object from webhook"""
    from_: str = Field(alias="from")
    id: str
    timestamp: str
    type: WebhookMessageType
    text: Optional[Dict[str, str]] = None  # {"body": "message text"}
    image: Optional[Dict[str, Any]] = None
    document: Optional[Dict[str, Any]] = None
    audio: Optional[Dict[str, Any]] = None
    video: Optional[Dict[str, Any]] = None

    class Config:
        populate_by_name = True


class WebhookStatusObject(BaseModel):
    """WhatsApp message status update from webhook"""
    id: str
    recipient_id: str
    status: WebhookStatus
    timestamp: str


class WebhookProfileObject(BaseModel):
    """WhatsApp profile information"""
    name: str


class WebhookContactObject(BaseModel):
    """WhatsApp contact information"""
    wa_id: str = Field(alias="wa_id")
    profile: WebhookProfileObject

    class Config:
        populate_by_name = True


class WebhookValue(BaseModel):
    """Value object containing messages or statuses"""
    messaging_product: str
    metadata: Dict[str, Any]
    contacts: Optional[List[WebhookContactObject]] = None
    messages: Optional[List[WebhookMessageObject]] = None
    statuses: Optional[List[WebhookStatusObject]] = None


class WebhookChange(BaseModel):
    """Change object containing values"""
    value: WebhookValue
    field: str


class WebhookEntry(BaseModel):
    """Entry object containing changes"""
    id: str
    changes: List[WebhookChange]


class WebhookPayload(BaseModel):
    """Complete webhook payload from Meta"""
    object: str = "whatsapp_business_account"
    entry: List[WebhookEntry]


class WebhookVerificationRequest(BaseModel):
    """Webhook verification request from Meta"""
    hub_mode: str = Field(alias="hub.mode")
    hub_challenge: str = Field(alias="hub.challenge")
    hub_verify_token: str = Field(alias="hub.verify_token")

    class Config:
        populate_by_name = True


# ============================================================================
# REST API Schemas (for dashboard/manual replies)
# ============================================================================
class SendMessageRequest(BaseModel):
    """Request to send a message"""
    conversation_id: str
    content: str
    message_type: str = "text"


class SendMessageResponse(BaseModel):
    """Response from sending a message"""
    message_id: str
    status: str
    wamid: Optional[str] = None


class ConversationStatusUpdate(BaseModel):
    """Update conversation status"""
    status: str  # ai_handled, escalated, closed
    notes: Optional[str] = None


# ============================================================================
# Authentication Schemas
# ============================================================================
class LoginRequest(BaseModel):
    """Tenant login request"""
    tenant_id: str
    email: str
    password: str  # In real app, use proper password auth


class LoginResponse(BaseModel):
    """Login response with JWT token"""
    access_token: str
    token_type: str = "bearer"
    tenant_id: str
    agent_id: Optional[str] = None


class TokenPayload(BaseModel):
    """JWT token payload"""
    tenant_id: str
    agent_id: Optional[str] = None
    exp: Optional[datetime] = None


# ============================================================================
# Health Check
# ============================================================================
class HealthCheckResponse(BaseModel):
    """Health check status"""
    status: str
    database: str
    redis: str
    llm: str
    embeddings: str
