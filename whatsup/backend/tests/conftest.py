import pytest
from app.config import Settings
from app.database import Base
import os


@pytest.fixture
def settings():
    """Provide test settings"""
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://localhost:6379/1",
        fernet_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",  # Valid base64 key for testing
        environment="testing",
    )


@pytest.fixture
def mock_db_session():
    """Mock database session for testing"""
    from unittest.mock import AsyncMock
    session = AsyncMock()
    return session
