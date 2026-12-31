"""Tests des arbitrages phase 2A : cookie, tenant JWT et routes tenant."""

import os
import uuid

import httpx
import pytest
from app.api import deps
from app.api.v1.endpoints import auth as auth_api
from app.api.v1.endpoints import chat as chat_api
from app.core.security import COOKIE_NAME
from app.main import app
from app.services.principal_service import DemoPrincipalStore
from httpx import ASGITransport

TEST_PASSWORD = os.environ["RAGTIME_DEMO_PASSWORD"]
ADMIN = "admin@ragtime.local"
ADMIN_ID = "00000000-0000-0000-0000-000000000101"
TENANT_A = uuid.UUID("00000000-0000-0000-0000-000000000001")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-000000000002")


@pytest.fixture
def arbitration_store(monkeypatch):
    store = DemoPrincipalStore()
    store.memberships[ADMIN_ID].add(TENANT_B)
    for module in (auth_api, deps, chat_api):
        monkeypatch.setattr(module, "get_principal_store", lambda: store)
    return store


@pytest.fixture
def fake_chat(monkeypatch):
    async def fake_stream_chat(request, last_event_id_header=None, principal=None):
        yield "data: {}\n\n"

    monkeypatch.setattr(chat_api.chat_service, "stream_chat", fake_stream_chat)


def client():
    return httpx.AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    )


async def login(http, tenant_id=TENANT_A):
    response = await http.post(
        "/api/v1/auth/login",
        json={
            "username": ADMIN,
            "password": TEST_PASSWORD,
            "tenant_id": str(tenant_id),
        },
    )
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_bearer_valide_sans_cookie_est_refuse(arbitration_store):
    async with client() as http:
        await login(http)
        token = http.cookies.get(COOKIE_NAME)
        assert token
    async with client() as http:
        response = await http.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401


@pytest.mark.asyncio
async def test_header_ne_peut_pas_changer_le_tenant_du_jwt(
    arbitration_store, fake_chat
):
    async with client() as http:
        await login(http, TENANT_A)
        response = await http.post(
            "/api/v1/chat/stream",
            json={"query": "test", "tenant_id": str(TENANT_B)},
            headers={"X-Tenant-ID": str(TENANT_B)},
        )
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_payload_ne_peut_pas_changer_le_tenant_du_jwt(
    arbitration_store, fake_chat
):
    async with client() as http:
        await login(http, TENANT_A)
        response = await http.post(
            "/api/v1/chat/stream",
            json={"query": "test", "tenant_id": str(TENANT_B)},
        )
        assert response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"/api/v1/tenants/{TENANT_A}/documents"),
        ("GET", f"/api/v1/tenants/{TENANT_A}/presets"),
        ("GET", "/api/v1/presets"),
    ],
)
async def test_documents_et_presets_exigent_un_principal(arbitration_store, method, path):
    async with client() as http:
        response = await http.request(method, path)
        assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"/api/v1/tenants/{TENANT_B}/documents"),
        ("GET", f"/api/v1/tenants/{TENANT_B}/presets"),
        ("GET", f"/api/v1/presets?tenant_id={TENANT_B}"),
    ],
)
async def test_documents_et_presets_refusent_un_autre_tenant_du_jwt(
    arbitration_store, method, path
):
    async with client() as http:
        await login(http, TENANT_A)
        response = await http.request(method, path)
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_documents_et_presets_ecriture_exigent_un_principal(arbitration_store):
    async with client() as http:
        upload = await http.post(
            f"/api/v1/tenants/{TENANT_A}/documents/upload",
            files={"file": ("test.md", b"test", "text/markdown")},
        )
        assert upload.status_code == 401
        preset = await http.post(
            f"/api/v1/tenants/{TENANT_A}/presets",
            json={"name": "Interdit"},
        )
        assert preset.status_code == 401


@pytest.mark.asyncio
async def test_flat_preset_body_ne_peut_pas_changer_le_tenant_du_jwt(arbitration_store):
    async with client() as http:
        await login(http, TENANT_A)
        response = await http.post(
            "/api/v1/presets",
            json={"name": "Interdit", "tenant_id": str(TENANT_B)},
        )
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_hierarchical_preset_write_refuse_un_autre_tenant_du_jwt(arbitration_store):
    async with client() as http:
        await login(http, TENANT_A)
        response = await http.post(
            f"/api/v1/tenants/{TENANT_B}/presets",
            json={"name": "Interdit"},
        )
        assert response.status_code == 403
