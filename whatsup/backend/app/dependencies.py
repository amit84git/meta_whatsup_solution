from typing import Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, event
from app.database import async_session_maker
from app.security import jwt_manager
from app.models import Tenant
from app.config import get_settings

settings = get_settings()
security = HTTPBearer()


async def get_db_session() -> AsyncSession:
    """Get database session with context variables support"""
    async with async_session_maker() as session:
        yield session


async def set_tenant_context(session: AsyncSession, tenant_id: str):
    """Set tenant context for RLS policies"""
    # This is called for each query to set the app.tenant_id for RLS
    connection = await session.connection()
    await connection.exec_driver_sql(f"SET app.tenant_id = '{tenant_id}'")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Extract and validate JWT token from request"""
    token = credentials.credentials
    try:
        payload = jwt_manager.decode_token(token)
        tenant_id: str = payload.get("tenant_id")
        agent_id: Optional[str] = payload.get("agent_id")
        
        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing tenant_id",
            )
        
        # Verify tenant exists
        result = await session.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        tenant = result.scalars().first()
        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Tenant not found",
            )
        
        # Set tenant context for RLS
        await set_tenant_context(session, tenant_id)
        
        return {
            "tenant_id": tenant_id,
            "agent_id": agent_id,
            "tenant": tenant,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
        )


async def get_tenant_from_webhook(
    phone_number_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> Tenant:
    """Get tenant by phone number ID from webhook payload"""
    result = await session.execute(
        select(Tenant).where(Tenant.meta_phone_number_id == phone_number_id)
    )
    tenant = result.scalars().first()
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tenant not found for phone_number_id: {phone_number_id}",
        )
    
    # Set tenant context for RLS
    await set_tenant_context(session, str(tenant.id))
    
    return tenant


async def validate_webhook_signature(
    request: Request,
    tenant: Tenant = Depends(get_tenant_from_webhook),
) -> bool:
    """Validate incoming webhook signature from Meta"""
    from app.security import webhook_validator
    
    signature = request.headers.get("X-Hub-Signature-256", "")
    body = await request.body()
    
    is_valid = webhook_validator.validate_signature(
        body.decode(),
        signature,
        settings.meta_app_secret,
    )
    
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )
    
    return True


class TenantContext:
    """Context manager for tenant-scoped operations"""
    
    def __init__(self, session: AsyncSession, tenant_id: str):
        self.session = session
        self.tenant_id = tenant_id
    
    async def __aenter__(self):
        await set_tenant_context(self.session, self.tenant_id)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
