"""Use Nomic Embed Text's 768-dimensional vectors.

Revision ID: 002_nomic_embedding_dimensions
Revises: 001_initial
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


revision = "002_nomic_embedding_dimensions"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_message_embeddings_hnsw", table_name="message_embeddings")
    op.alter_column(
        "message_embeddings",
        "embedding",
        new_column_name="embedding_bge_m3_legacy",
        existing_type=Vector(1024),
        nullable=True,
    )
    op.add_column(
        "message_embeddings",
        sa.Column("embedding", Vector(768), nullable=True),
    )
    op.execute(
        """
        CREATE INDEX ix_message_embeddings_hnsw
        ON message_embeddings
        USING hnsw (embedding vector_cosine_ops)
        WITH (m=16, ef_construction=200)
        WHERE embedding IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_message_embeddings_hnsw", table_name="message_embeddings")
    op.execute(
        "DELETE FROM message_embeddings WHERE embedding_bge_m3_legacy IS NULL"
    )
    op.drop_column("message_embeddings", "embedding")
    op.alter_column(
        "message_embeddings",
        "embedding_bge_m3_legacy",
        new_column_name="embedding",
        existing_type=Vector(1024),
        nullable=False,
    )
    op.execute(
        """
        CREATE INDEX ix_message_embeddings_hnsw
        ON message_embeddings
        USING hnsw (embedding vector_cosine_ops)
        WITH (m=16, ef_construction=200)
        """
    )
