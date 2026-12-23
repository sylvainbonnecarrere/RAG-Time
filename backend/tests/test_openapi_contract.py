"""
RAGTIME Tests — Suite de Tests TDD & Non-Régression du Contrat OpenAPI (Jalon 4 / TNR-01)
Vérifie :
1. La validité OpenAPI 3.1.0 et la présence des endpoints critiques REST/SSE/Observabilité
2. Le typage strict (Zéro dict brut sans schéma) des routes /, /health, /auth/logout, /auth/me
3. L'inclusion complète des 8 contrats d'événements SSE, MessageSourceDTO et StructuredErrorDTO
4. L'invariant TNR-01 : le fichier officiel /openapi.json à la racine est 100 % synchrone avec app.openapi()
"""

import json
from pathlib import Path

import httpx
import pytest
from app.main import app, generate_openapi_schema, normalize_openapi_for_contract_diff
from httpx import ASGITransport

REPO_ROOT = Path(__file__).resolve().parents[2]
OPENAPI_FILE = REPO_ROOT / "openapi.json"


def test_openapi_schema_metadata_and_version() -> None:
    """Vérifie les métadonnées canoniques OpenAPI 3.1.0 générées par FastAPI."""
    schema = generate_openapi_schema()
    assert schema["openapi"].startswith("3.1.")
    assert schema["info"]["title"] == "RAGTIME API"
    assert schema["info"]["version"] == "1.0.0"
    assert len(schema["paths"]) >= 26
    assert "components" in schema and "schemas" in schema["components"]


def test_openapi_critical_paths_and_typed_responses() -> None:
    """
    Vérifie que chaque endpoint socle est déclaré et que /, /health,
    /api/v1/auth/logout et /api/v1/auth/me disposent d'un $ref Pydantic explicite.
    """
    schema = generate_openapi_schema()
    paths = schema["paths"]

    required_paths = [
        "/",
        "/health",
        "/metrics",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/tenants",
        "/api/v1/tenants/{tenant_id}",
        "/api/v1/tenants/{tenant_id}/documents",
        "/api/v1/tenants/{tenant_id}/documents/upload",
        "/api/v1/tenants/{tenant_id}/documents/scrape",
        "/api/v1/tenants/{tenant_id}/documents/dry-run",
        "/api/v1/tenants/{tenant_id}/presets",
        "/api/v1/tenants/{tenant_id}/presets/{preset_id}/set-default",
        "/api/v1/presets",
        "/api/v1/presets/active",
        "/api/v1/chat/stream",
        "/api/v1/chat/conversations/{conversation_id}/stream",
    ]
    for p in required_paths:
        assert p in paths, f"Route manquante dans OpenAPI : {p}"

    # Vérifier le typage strict ($ref) sur les endpoints utilitaires
    typed_checks = [
        ("/", "get", "RootStatusResponse"),
        ("/health", "get", "HealthCheckResponse"),
        ("/api/v1/auth/logout", "post", "LogoutResponse"),
        ("/api/v1/auth/me", "get", "CurrentUserResponse"),
    ]
    for path, method, expected_schema in typed_checks:
        op = paths[path][method]
        resp_200 = op["responses"]["200"]["content"]["application/json"]["schema"]
        assert resp_200.get("$ref") == f"#/components/schemas/{expected_schema}", (
            f"{method.upper()} {path} doit référencer {expected_schema}"
        )


def test_openapi_includes_all_8_sse_contracts_and_mandatory_fields_tnr_01() -> None:
    """
    TNR-01 : Vérifie l'exposition complète des DTOs SSE (8 événements),
    des sources thermiques (MessageSourceDTO) et l'intégrité des champs obligatoires.
    """
    schema = generate_openapi_schema()
    schemas = schema["components"]["schemas"]

    expected_schemas = [
        "ChatStreamRequest",
        "SSEEventType",
        "SSEStreamEvent",
        "ChunkMetadataDTO",
        "MessageSourceDTO",
        "MessageStartedPayload",
        "RetrievalStartedPayload",
        "RetrievalCompletedPayload",
        "GenerationStartedPayload",
        "GenerationDeltaPayload",
        "SourcesAvailablePayload",
        "MessageCompletedPayload",
        "MessageFailedPayload",
        "StructuredErrorDTO",
        "RootStatusResponse",
        "HealthCheckResponse",
        "LogoutResponse",
        "CurrentUserResponse",
        "TenantRead",
        "RagPresetRead",
        "DocumentRead",
        "DryRunSimulationResponse",
    ]
    for name in expected_schemas:
        assert name in schemas, f"Schéma manquant dans components.schemas : {name}"

    # Vérification non-régression binaire des champs obligatoires (TNR-01)
    assert {"id", "name", "slug", "system_prompt"}.issubset(
        set(schemas["TenantRead"].get("required", []))
    )
    assert {"id", "name", "slug", "category", "system_prompt"}.issubset(
        set(schemas["TenantRead"].get("properties", {}).keys())
    )
    assert {"id", "chunk_id", "document_id", "document_name", "location", "similarity_score", "excerpt", "metadata"}.issubset(
        set(schemas["MessageSourceDTO"].get("required", []))
    )
    assert {"message_id", "total_tokens", "time_to_first_token_ms", "tokens_per_second", "total_duration_ms"}.issubset(
        set(schemas["MessageCompletedPayload"].get("required", []))
    )
    assert {"error_code", "message_user_safe", "correlation_id"}.issubset(
        set(schemas["MessageFailedPayload"].get("required", []))
    )
    assert {"code", "message_user_safe", "correlation_id"}.issubset(
        set(schemas["StructuredErrorDTO"].get("required", []))
    )


def test_exported_openapi_json_matches_app_schema_tnr_01() -> None:
    """
    TNR-01 : Vérifie que le fichier officiel /openapi.json existe à la racine du projet
    et correspond sémantiquement au contrat généré par FastAPI (routes, DTOs, types, champs requis)
    tout en restant tolérant aux variations cosmétiques mineures entre versions FastAPI/Pydantic.
    """
    assert OPENAPI_FILE.exists(), "Le fichier officiel /openapi.json est absent. Exécutez scripts/export_openapi.py."
    disk_schema = normalize_openapi_for_contract_diff(json.loads(OPENAPI_FILE.read_text(encoding="utf-8")))
    live_schema = normalize_openapi_for_contract_diff(generate_openapi_schema())
    assert disk_schema == live_schema, (
        "Dérive détectée entre /openapi.json et app.openapi() ! Exécutez `python scripts/export_openapi.py`."
    )


def test_openapi_normalization_still_detects_breaking_contract_changes_tnr_01() -> None:
    """
    TNR-01 : Vérifie que la normalisation cosmétique continue de détecter
    immédiatement toute suppression de champ obligatoire ou de route.
    """
    baseline = generate_openapi_schema()
    broken = json.loads(json.dumps(baseline))
    broken["components"]["schemas"]["TenantRead"]["properties"].pop("slug", None)
    assert normalize_openapi_for_contract_diff(baseline) != normalize_openapi_for_contract_diff(broken)


@pytest.mark.asyncio
async def test_openapi_http_endpoint_returns_official_schema() -> None:
    """Vérifie que GET /openapi.json exposé par FastAPI est conforme au fichier exporté."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/openapi.json")
        assert res.status_code == 200
        assert "application/json" in res.headers["content-type"]
        http_schema = res.json()
        assert http_schema == generate_openapi_schema()
