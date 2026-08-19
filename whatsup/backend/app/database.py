from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base
from app.config import get_settings

settings = get_settings()

# SQLAlchemy engine
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    future=True,
    pool_size=20,
    max_overflow=0,
)

# Session factory
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# Base class for all models
Base = declarative_base()


async def get_db_session() -> AsyncSession:
    """Dependency to get database session"""
    async with async_session_maker() as session:
        yield session


async def init_db():
    """Initialize database tables (for testing)"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
