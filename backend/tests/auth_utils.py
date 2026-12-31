"""Helpers de tests : client démo authentifié sans contourner les contrôles."""

import os
from contextlib import asynccontextmanager

import httpx

TEST_PASSWORD = os.environ["RAGTIME_DEMO_PASSWORD"]
DEFAULT_TENANT = "00000000-0000-0000-0000-000000000001"


async def select_tenant(client: httpx.AsyncClient, tenant_id: str) -> None:
    """Change explicitement le JWT de test après une création admin de tenant."""
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin@ragtime.local",
            "password": TEST_PASSWORD,
            "tenant_id": tenant_id,
        },
    )
    assert response.status_code == 200, response.text


@asynccontextmanager
async def authenticated_client(transport):
    """Ouvre un client avec un JWT démo valide sur le tenant par défaut."""
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "username": "admin@ragtime.local",
                "password": TEST_PASSWORD,
                "tenant_id": DEFAULT_TENANT,
            },
        )
        assert response.status_code == 200, response.text
        yield client
