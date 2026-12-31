"""Tests d'intégration du store principal PostgreSQL phase 2A."""

import os
import uuid

import pytest
import pytest_asyncio
from app.core.database import async_session_factory
from app.core.security import get_password_hash
from app.models.security import AppUser, Conversation, TenantMembership
from app.models.tenants import Tenant
from app.services.principal_service import (
    AmbiguousTenantError,
    AuthorizationError,
    ConversationNotFoundError,
    DatabasePrincipalStore,
)
from sqlalchemy import delete

TEST_PASSWORD = os.environ["RAGTIME_DEMO_PASSWORD"]


@pytest_asyncio.fixture
async def db_context():
    store = DatabasePrincipalStore()
    user = AppUser(
        id=uuid.uuid4(),
        username=f"phase2a-{uuid.uuid4().hex}",
        hashed_password=get_password_hash(TEST_PASSWORD),
        role="admin",
        is_active=True,
    )
    other_user = AppUser(
        id=uuid.uuid4(),
        username=f"phase2a-other-{uuid.uuid4().hex}",
        hashed_password=get_password_hash(TEST_PASSWORD),
        role="auditor",
        is_active=True,
    )
    tenant = Tenant(
        id=uuid.uuid4(),
        name="Phase 2A",
        slug=f"phase2a-{uuid.uuid4().hex[:8]}",
        category="tech",
        system_prompt="test",
        is_active=True,
    )
    other_tenant = Tenant(
        id=uuid.uuid4(),
        name="Phase 2A autre",
        slug=f"phase2a-other-{uuid.uuid4().hex[:8]}",
        category="tech",
        system_prompt="test",
        is_active=True,
    )
    async with async_session_factory() as session:
        session.add(user)
        session.add(other_user)
        session.add(tenant)
        session.add(other_tenant)
        await session.commit()
        session.add(TenantMembership(user_id=user.id, tenant_id=tenant.id, is_active=True))
        session.add(TenantMembership(user_id=other_user.id, tenant_id=tenant.id, is_active=True))
        await session.commit()
    try:
        yield store, user, other_user, tenant, other_tenant
    finally:
        async with async_session_factory() as session:
            await session.execute(delete(Conversation).where(Conversation.tenant_id.in_([tenant.id, other_tenant.id])))
            await session.execute(delete(TenantMembership).where(TenantMembership.tenant_id.in_([tenant.id, other_tenant.id])))
            await session.execute(delete(AppUser).where(AppUser.id.in_([user.id, other_user.id])))
            await session.execute(delete(Tenant).where(Tenant.id.in_([tenant.id, other_tenant.id])))
            await session.commit()


@pytest.mark.asyncio
async def test_database_store_authenticate_and_reject_arbitrary_tenant(db_context):
    store, user, _, tenant, other_tenant = db_context
    principal = await store.authenticate(user.username, TEST_PASSWORD)
    assert principal.tenant_id == tenant.id
    with pytest.raises(AuthorizationError):
        await store.authenticate(user.username, TEST_PASSWORD, other_tenant.id)


@pytest.mark.asyncio
async def test_database_store_rejects_ambiguous_and_inactive_tenants(db_context):
    store, user, _, tenant, other_tenant = db_context
    async with async_session_factory() as session:
        session.add(TenantMembership(user_id=user.id, tenant_id=other_tenant.id, is_active=True))
        await session.commit()
    with pytest.raises(AmbiguousTenantError):
        await store.authenticate(user.username, TEST_PASSWORD)
    selected = await store.authenticate(user.username, TEST_PASSWORD, other_tenant.id)
    assert selected.tenant_id == other_tenant.id

    async with async_session_factory() as session:
        inactive = await session.get(Tenant, other_tenant.id)
        inactive.is_active = False
        session.add(inactive)
        await session.commit()
    loaded = await store.load_principal(str(user.id), user.username)
    assert tenant.id in loaded.tenant_ids
    assert other_tenant.id not in loaded.tenant_ids


@pytest.mark.asyncio
async def test_database_store_conversation_ownership(db_context):
    store, user, other_user, tenant, _ = db_context
    owner = await store.authenticate(user.username, TEST_PASSWORD)
    other = await store.authenticate(other_user.username, TEST_PASSWORD)
    conversation_id = uuid.uuid4()
    await store.create_conversation(conversation_id, owner)
    await store.get_conversation(conversation_id, owner)
    with pytest.raises(ConversationNotFoundError):
        await store.get_conversation(conversation_id, other)
    assert (await store.load_principal(str(user.id), user.username)).tenant_ids == (tenant.id,)
