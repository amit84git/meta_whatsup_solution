from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import (
    Column,
    String,
    UUID,
    DateTime,
    Boolean,
    Text,
    ForeignKey,
    Enum as SQLEnum,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from app.database import Base
import uuid


class ConversationStatus(str, Enum):
    AI_HANDLED = "ai_handled"
    ESCALATED = "escalated"
    CLOSED = "closed"


class MessageDirection(str, Enum):
    IN = "in"
    OUT = "out"


class MessageStatus(str, Enum):
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


class TenantPlan(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


# ============================================================================
# Tenant Model
# ============================================================================
class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    meta_phone_number_id = Column(String(255), unique=True, nullable=False, index=True)
    meta_waba_id = Column(String(255), nullable=False)
    access_token_encrypted = Column(Text, nullable=False)
    webhook_verify_token = Column(String(255), nullable=False)
    plan = Column(SQLEnum(TenantPlan), default=TenantPlan.FREE, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    contacts = relationship("Contact", back_populates="tenant", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="tenant", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="tenant", cascade="all, delete-orphan")
    agents = relationship("Agent", back_populates="tenant", cascade="all, delete-orphan")
    message_embeddings = relationship("MessageEmbedding", back_populates="tenant", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Tenant {self.name}>"


# ============================================================================
# Contact Model
# ============================================================================
class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "wa_id", name="uq_tenant_wa_id"),
        Index("ix_contact_tenant_id", "tenant_id"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    wa_id = Column(String(255), nullable=False)  # WhatsApp ID (phone number)
    display_name = Column(String(255), nullable=True)
    metadata_json = Column("metadata", JSONB, default={})
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="contacts")
    conversations = relationship("Conversation", back_populates="contact", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Contact {self.display_name} ({self.wa_id})>"


# ============================================================================
# Conversation Model
# ============================================================================
class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversation_tenant_id", "tenant_id"),
        Index("ix_conversation_contact_id", "contact_id"),
        Index("ix_conversation_status", "status"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    contact_id = Column(PG_UUID(as_uuid=True), ForeignKey("contacts.id"), nullable=False)
    status = Column(SQLEnum(ConversationStatus), default=ConversationStatus.AI_HANDLED, nullable=False)
    assigned_agent_id = Column(PG_UUID(as_uuid=True), ForeignKey("agents.id"), nullable=True)
    metadata_json = Column("metadata", JSONB, default={})
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="conversations")
    contact = relationship("Contact", back_populates="conversations")
    assigned_agent = relationship("Agent", foreign_keys=[assigned_agent_id])
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Conversation {self.id} ({self.status})>"


# ============================================================================
# Message Model
# ============================================================================
class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_message_tenant_id", "tenant_id"),
        Index("ix_message_conversation_id", "conversation_id"),
        Index("ix_message_direction", "direction"),
        Index("ix_message_created_at", "created_at"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    conversation_id = Column(PG_UUID(as_uuid=True), ForeignKey("conversations.id"), nullable=False)
    direction = Column(SQLEnum(MessageDirection), nullable=False)  # in or out
    message_type = Column(String(50), nullable=False)  # text, image, document, etc.
    content = Column(Text, nullable=False)
    wamid = Column(String(255), nullable=True)  # WhatsApp message ID
    status = Column(SQLEnum(MessageStatus), default=MessageStatus.SENT, nullable=False)
    metadata_json = Column("metadata", JSONB, default={})  # sender_name, etc.
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="messages")
    conversation = relationship("Conversation", back_populates="messages")
    embedding = relationship("MessageEmbedding", back_populates="message", uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Message {self.id} ({self.direction})>"


# ============================================================================
# Agent Model
# ============================================================================
class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        Index("ix_agent_tenant_id", "tenant_id"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    metadata_json = Column("metadata", JSONB, default={})  # phone, role, etc.
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="agents")

    def __repr__(self):
        return f"<Agent {self.name}>"


# ============================================================================
# Message Embedding Model (for RAG)
# ============================================================================
class MessageEmbedding(Base):
    __tablename__ = "message_embeddings"
    __table_args__ = (
        Index("ix_embedding_tenant_id", "tenant_id"),
        Index("ix_embedding_message_id", "message_id"),
    )

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    message_id = Column(PG_UUID(as_uuid=True), ForeignKey("messages.id"), nullable=False)
    embedding = Column(Vector(768), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="message_embeddings")
    message = relationship("Message", back_populates="embedding")

    def __repr__(self):
        return f"<MessageEmbedding {self.message_id}>"
