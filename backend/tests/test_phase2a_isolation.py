"""Tests négatifs d'isolation multi-tenant avec un store de démo isolé.

Ces tests vérifient la couche applicative. Ils ne remplacent pas les tests RLS
PostgreSQL réels, qui doivent être exécutés séparément sur une base jetable.
"""

import os
import uuid

import httpx
import pytest
from app.api import deps
from app.api.v1.endpoints import auth as auth_api
from app.api.v1.endpoints import chat as chat_api
from app.core.security import get_password_hash
from app.main import app
from app.services.principal_service import DemoPrincipalStore
from httpx import ASGITransport

TEST_PASSWORD = os.environ["RAGTIME_DEMO_PASSWORD"]
TENANT_A = uuid.UUID("00000000-0000-0000-0000-0000000000a1")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-0000000000b2")
USER_A = "00000000-0000-0000-0000-0000000000a1"
USER_B = "00000000-0000-0000-0000-0000000000b2"


def make_store():
    users = {
        "user-a@test": {
            "id": USER_A,
            "username": "user-a@test",
            "hashed_password": get_password_hash(TEST_PASSWORD),
            "role": "user",
            "tenant_id": str(TENANT_A),
        },
        "user-b@test": {
            "id": USER_B,
            "username": "user-b@test",
            "hashed_password": get_password_hash(TEST_PASSWORD),
            "role": "user",
            "tenant_id": str(TENANT_B),
        },
    }
    store = DemoPrincipalStore(users=users)
    store.memberships[USER_A] = {TENANT_A, TENANT_B}
    store.memberships[USER_B] = {TENANT_B}
    return store


@pytest.fixture
def isolated_store(monkeypatch):
    store = make_store()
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


async def login(http, username, tenant_id):
    response = await http.post(
        "/api/v1/auth/login",
        json={"username": username, "password": TEST_PASSWORD, "tenant_id": str(tenant_id)},
    )
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_conversation_cross_tenant_est_refusee_meme_pour_un_utilisateur_autorise(
    isolated_store, fake_chat
):
    conversation_id = uuid.uuid4()
    principal_a = await isolated_store.authenticate("user-a@test", TEST_PASSWORD, TENANT_A)
    await isolated_store.create_conversation(conversation_id, principal_a)

    async with client() as http:
        await login(http, "user-a@test", TENANT_A)
        # Le même utilisateur change de tenant valide : la conversation de A
        # ne doit pas être réutilisable dans le contexte B.
        await login(http, "user-a@test", TENANT_B)
        response = await http.post(
            f"/api/v1/chat/conversations/{conversation_id}/stream",
            json={"query": "test", "tenant_id": str(TENANT_B)},
        )
        assert response.status_code == 404


@pytest.mark.asyncio
async def test_conversation_cross_utilisateur_est_refusee_dans_son_propre_tenant(
    isolated_store, fake_chat
):
    conversation_id = uuid.uuid4()
    principal_a = await isolated_store.authenticate("user-a@test", TEST_PASSWORD, TENANT_B)
    await isolated_store.create_conversation(conversation_id, principal_a)

    async with client() as http:
        await login(http, "user-b@test", TENANT_B)
        response = await http.post(
            "/api/v1/chat/stream",
            json={
                "query": "test",
                "tenant_id": str(TENANT_B),
                "conversation_id": str(conversation_id),
            },
        )
        assert response.status_code == 404


@pytest.mark.asyncio
async def test_conversation_propre_dans_le_meme_tenant_reste_acceptee(isolated_store, fake_chat):
    conversation_id = uuid.uuid4()
    principal_a = await isolated_store.authenticate("user-a@test", TEST_PASSWORD, TENANT_A)
    await isolated_store.create_conversation(conversation_id, principal_a)

    async with client() as http:
        await login(http, "user-a@test", TENANT_A)
        response = await http.post(
            f"/api/v1/chat/conversations/{conversation_id}/stream",
            json={"query": "test", "tenant_id": str(TENANT_A)},
        )
        assert response.status_code == 200
