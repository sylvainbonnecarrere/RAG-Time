"""Tests unitaires des autorisation phase 2A avec store de démo isolé."""

import os
import uuid

import httpx
import pytest
from app.api import deps
from app.api.v1.endpoints import auth as auth_api
from app.api.v1.endpoints import chat as chat_api
from app.core.security import COOKIE_NAME, create_access_token
from app.main import app
from app.services.principal_service import DemoPrincipalStore
from httpx import ASGITransport

TEST_PASSWORD = os.environ["RAGTIME_DEMO_PASSWORD"]
ADMIN = "admin@ragtime.local"
AUDITOR = "auditeur@ragtime.local"
DEFAULT_TENANT = uuid.UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture
def store(monkeypatch):
    store = DemoPrincipalStore()
    store.conversations.clear()
    for module in (auth_api, deps, chat_api):
        monkeypatch.setattr(module, "get_principal_store", lambda: store)
    return store


@pytest.fixture
def fake_chat(monkeypatch):
    async def fake_stream_chat(request, last_event_id_header=None, principal=None):
        yield "data: {}\n\n"

    monkeypatch.setattr(chat_api.chat_service, "stream_chat", fake_stream_chat)


def client():
    return httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def login(client, username=ADMIN, tenant_id=None):
    payload = {"username": username, "password": TEST_PASSWORD}
    if tenant_id is not None:
        payload["tenant_id"] = str(tenant_id)
    return await client.post("/api/v1/auth/login", json=payload)


@pytest.mark.asyncio
async def test_jwt_absent_ou_invalide_est_refuse(store):
    async with client() as http:
        missing = await http.post(
            "/api/v1/chat/stream",
            json={"query": "test", "tenant_id": str(DEFAULT_TENANT)},
        )
        assert missing.status_code == 401
        invalid = await http.post(
            "/api/v1/chat/stream",
            json={"query": "test", "tenant_id": str(DEFAULT_TENANT)},
            headers={"Authorization": "Bearer invalide"},
        )
        assert invalid.status_code == 401


@pytest.mark.asyncio
async def test_login_rejette_un_tenant_arbitraire(store):
    async with client() as http:
        response = await login(http, tenant_id=uuid.uuid4())
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_login_exige_un_selection_quand_plusieurs_tenants(store):
    store.memberships["00000000-0000-0000-0000-000000000101"].add(uuid.uuid4())
    async with client() as http:
        ambiguous = await login(http)
        assert ambiguous.status_code == 400
        selected = await login(http, tenant_id=DEFAULT_TENANT)
        assert selected.status_code == 200
        assert selected.json()["tenant_id"] == str(DEFAULT_TENANT)


@pytest.mark.asyncio
async def test_tenant_inactif_ou_sans_membership_est_refuse(monkeypatch):
    store = DemoPrincipalStore(active_tenants=set())
    for module in (auth_api, deps, chat_api):
        monkeypatch.setattr(module, "get_principal_store", lambda: store)
    async with client() as http:
        response = await login(http)
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_header_et_payload_discordants_sont_refuses(store, fake_chat):
    store.memberships["00000000-0000-0000-0000-000000000101"].add(uuid.uuid4())
    other_tenant = next(
        tenant_id
        for tenant_id in store.memberships["00000000-0000-0000-0000-000000000101"]
        if tenant_id != DEFAULT_TENANT
    )
    async with client() as http:
        assert (await login(http, tenant_id=DEFAULT_TENANT)).status_code == 200
        response = await http.post(
            "/api/v1/chat/stream",
            json={"query": "test", "tenant_id": str(DEFAULT_TENANT)},
            headers={"X-Tenant-ID": str(other_tenant)},
        )
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_tenant_ambigu_sans_tenant_dans_jwt_est_refuse(store, fake_chat):
    store.memberships["00000000-0000-0000-0000-000000000101"].add(uuid.uuid4())
    principal = await store.authenticate(ADMIN, TEST_PASSWORD, DEFAULT_TENANT)
    token_without_tenant = create_access_token(
        {
            "sub": principal.user_id,
            "username": principal.username,
            "role": principal.role,
        }
    )
    async with client() as http:
        http.cookies.set(COOKIE_NAME, token_without_tenant)
        response = await http.post("/api/v1/chat/stream", json={"query": "test"})
        assert response.status_code == 400


@pytest.mark.asyncio
async def test_conversation_etrangere_est_refusee_dans_payload_et_path(store, fake_chat):
    conversation_id = uuid.uuid4()
    admin_principal = await store.authenticate(ADMIN, TEST_PASSWORD)
    await store.create_conversation(conversation_id, admin_principal)
    async with client() as http:
        assert (await login(http, username=AUDITOR)).status_code == 200
        payload_response = await http.post(
            "/api/v1/chat/stream",
            json={
                "query": "test",
                "tenant_id": str(DEFAULT_TENANT),
                "conversation_id": str(conversation_id),
            },
        )
        assert payload_response.status_code == 404
        path_response = await http.post(
            f"/api/v1/chat/conversations/{conversation_id}/stream",
            json={"query": "test", "tenant_id": str(DEFAULT_TENANT)},
        )
        assert path_response.status_code == 404


@pytest.mark.asyncio
async def test_conversation_propre_est_acceptee(store, fake_chat):
    conversation_id = uuid.uuid4()
    principal = await store.authenticate(ADMIN, TEST_PASSWORD)
    await store.create_conversation(conversation_id, principal)
    async with client() as http:
        assert (await login(http)).status_code == 200
        response = await http.post(
            f"/api/v1/chat/conversations/{conversation_id}/stream",
            json={"query": "test", "tenant_id": str(DEFAULT_TENANT)},
        )
        assert response.status_code == 200


@pytest.mark.asyncio
async def test_role_auditeur_ne_peut_pas_creer_un_tenant(store):
    async with client() as http:
        assert (await login(http, username=AUDITOR)).status_code == 200
        response = await http.post(
            "/api/v1/tenants",
            json={
                "name": "Interdit",
                "slug": f"interdit-{uuid.uuid4().hex[:6]}",
                "system_prompt": "test",
            },
        )
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_jwt_tenant_arbitraire_est_refuse(store, fake_chat):
    principal = await store.authenticate(ADMIN, TEST_PASSWORD)
    token = create_access_token(
        {
            "sub": principal.user_id,
            "username": principal.username,
            "role": principal.role,
            "tenant_id": str(uuid.uuid4()),
        }
    )
    async with client() as http:
        http.cookies.set(COOKIE_NAME, token)
        response = await http.post("/api/v1/chat/stream", json={"query": "test"})
        assert response.status_code == 403
