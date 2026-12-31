"""
Configuration Pytest pour le Backend RAGTIME (US-DEVOPS-04)
Fournit les fixtures asynchrones pour tester l'API FastAPI et le Fast-Mock Ollama.
"""

import os
import uuid

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport
from tests.mocks.ollama_mock import FastMockOllamaClient

os.environ["RAGTIME_DEMO_PASSWORD"] = os.environ.get("RAGTIME_DEMO_PASSWORD") or os.urandom(32).hex()


@pytest.fixture
def mock_ollama():
    """Fournit une instance du Fast-Mock Ollama déterministe."""
    return FastMockOllamaClient()


@pytest_asyncio.fixture
async def async_client():
    """Client HTTP asynchrone pointant sur l'application FastAPI en mémoire (ASGI)."""
    from app.main import app

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest_asyncio.fixture(autouse=True)
async def cleanup_database_connections():
    """Garantit la libération et fermeture propre des connexions après chaque test."""
    yield
    from app.core.database import engine
    await engine.dispose()


@pytest.fixture(autouse=True)
def reset_demo_principal_state():
    """Isole les memberships et conversations du store de démo entre les tests."""
    from app.services.principal_service import MOCK_USERS_DB, demo_principal_store

    demo_principal_store.memberships = {
        user["id"]: {uuid.UUID(user["tenant_id"])} for user in MOCK_USERS_DB.values()
    }
    demo_principal_store.conversations.clear()
    yield
