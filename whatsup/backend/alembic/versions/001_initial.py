"""Initial schema with multi-tenancy and RLS

Revision ID: 001_initial
Revises:
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision = '001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute('CREATE EXTENSION IF NOT EXISTS "vector"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')

    # =====================================================================
    # Tenants Table
    # =====================================================================
    op.create_table(
        'tenants',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("uuid_generate_v4()"), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('meta_phone_number_id', sa.String(255), nullable=False, unique=True),
        sa.Column('meta_waba_id', sa.String(255), nullable=False),
        sa.Column('access_token_encrypted', sa.Text, nullable=False),
        sa.Column('webhook_verify_token', sa.String(255), nullable=False),
        sa.Column('plan', sa.Enum('free', 'pro', 'enterprise', name='tenantplan'), nullable=False, server_default='free'),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
    )
    op.create_index('ix_tenants_meta_phone_number_id', 'tenants', ['meta_phone_number_id'])

    # =====================================================================
    # Contacts Table (tenant-scoped)
    # =====================================================================
    op.create_table(
        'contacts',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("uuid_generate_v4()"), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('wa_id', sa.String(255), nullable=False),
        sa.Column('display_name', sa.String(255), nullable=True),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
        sa.UniqueConstraint('tenant_id', 'wa_id', name='uq_tenant_wa_id'),
    )
    op.create_index('ix_contacts_tenant_id', 'contacts', ['tenant_id'])

    # =====================================================================
    # Agents Table (tenant-scoped)
    # =====================================================================
    op.create_table(
        'agents',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("uuid_generate_v4()"), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('is_available', sa.Boolean, nullable=False, server_default='true'),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
    )
    op.create_index('ix_agents_tenant_id', 'agents', ['tenant_id'])

    # =====================================================================
    # Conversations Table (tenant-scoped)
    # =====================================================================
    op.create_table(
        'conversations',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("uuid_generate_v4()"), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('contact_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('status', sa.Enum('ai_handled', 'escalated', 'closed', name='conversationstatus'), nullable=False, server_default='ai_handled'),
        sa.Column('assigned_agent_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
        sa.ForeignKeyConstraint(['contact_id'], ['contacts.id'], ),
        sa.ForeignKeyConstraint(['assigned_agent_id'], ['agents.id'], ),
    )
    op.create_index('ix_conversations_tenant_id', 'conversations', ['tenant_id'])
    op.create_index('ix_conversations_contact_id', 'conversations', ['contact_id'])
    op.create_index('ix_conversations_status', 'conversations', ['status'])

    # =====================================================================
    # Messages Table (tenant-scoped)
    # =====================================================================
    op.create_table(
        'messages',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("uuid_generate_v4()"), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('conversation_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('direction', sa.Enum('in', 'out', name='messagedirection'), nullable=False),
        sa.Column('message_type', sa.String(50), nullable=False),
        sa.Column('content', sa.Text, nullable=False),
        sa.Column('wamid', sa.String(255), nullable=True),
        sa.Column('status', sa.Enum('sent', 'delivered', 'read', 'failed', name='messagestatus'), nullable=False, server_default='sent'),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ),
    )
    op.create_index('ix_messages_tenant_id', 'messages', ['tenant_id'])
    op.create_index('ix_messages_conversation_id', 'messages', ['conversation_id'])
    op.create_index('ix_messages_direction', 'messages', ['direction'])
    op.create_index('ix_messages_created_at', 'messages', ['created_at'])

    # =====================================================================
    # Message Embeddings Table (for RAG, tenant-scoped)
    # =====================================================================
    op.create_table(
        'message_embeddings',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("uuid_generate_v4()"), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('message_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('embedding', Vector(1024), nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ),
        sa.ForeignKeyConstraint(['message_id'], ['messages.id'], ),
    )
    op.create_index('ix_message_embeddings_tenant_id', 'message_embeddings', ['tenant_id'])
    op.create_index('ix_message_embeddings_message_id', 'message_embeddings', ['message_id'])
    # Create HNSW index for similarity search
    op.execute('''
        CREATE INDEX "ix_message_embeddings_hnsw"
        ON message_embeddings
        USING hnsw (embedding vector_cosine_ops)
        WITH (m=16, ef_construction=200)
    ''')

    # =====================================================================
    # Row-Level Security (RLS) Policies for Multi-Tenancy
    # =====================================================================

    # Enable RLS on tenant-scoped tables
    op.execute("ALTER TABLE contacts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE conversations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE messages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE agents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE message_embeddings ENABLE ROW LEVEL SECURITY")

    # RLS Policy: contacts - only own tenant
    op.execute("""
        CREATE POLICY "contacts_tenant_isolation" ON contacts
        FOR ALL USING (tenant_id = current_setting('app.tenant_id')::uuid)
    """)

    # RLS Policy: conversations - only own tenant
    op.execute("""
        CREATE POLICY "conversations_tenant_isolation" ON conversations
        FOR ALL USING (tenant_id = current_setting('app.tenant_id')::uuid)
    """)

    # RLS Policy: messages - only own tenant
    op.execute("""
        CREATE POLICY "messages_tenant_isolation" ON messages
        FOR ALL USING (tenant_id = current_setting('app.tenant_id')::uuid)
    """)

    # RLS Policy: agents - only own tenant
    op.execute("""
        CREATE POLICY "agents_tenant_isolation" ON agents
        FOR ALL USING (tenant_id = current_setting('app.tenant_id')::uuid)
    """)

    # RLS Policy: message_embeddings - only own tenant
    op.execute("""
        CREATE POLICY "message_embeddings_tenant_isolation" ON message_embeddings
        FOR ALL USING (tenant_id = current_setting('app.tenant_id')::uuid)
    """)


def downgrade() -> None:
    # Drop RLS policies
    op.execute("DROP POLICY IF EXISTS message_embeddings_tenant_isolation ON message_embeddings")
    op.execute("DROP POLICY IF EXISTS agents_tenant_isolation ON agents")
    op.execute("DROP POLICY IF EXISTS messages_tenant_isolation ON messages")
    op.execute("DROP POLICY IF EXISTS conversations_tenant_isolation ON conversations")
    op.execute("DROP POLICY IF EXISTS contacts_tenant_isolation ON contacts")

    # Disable RLS
    op.execute("ALTER TABLE message_embeddings DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE agents DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE messages DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE conversations DISABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE contacts DISABLE ROW LEVEL SECURITY")

    # Drop tables
    op.drop_table('message_embeddings')
    op.drop_table('messages')
    op.drop_table('conversations')
    op.drop_table('agents')
    op.drop_table('contacts')
    op.drop_table('tenants')

    # Drop enums
    op.execute("DROP TYPE IF EXISTS messagestatus")
    op.execute("DROP TYPE IF EXISTS messagedirection")
    op.execute("DROP TYPE IF EXISTS conversationstatus")
    op.execute("DROP TYPE IF EXISTS tenantplan")
