"""
RAGTIME Sovereign Backend — Passerelle API REST, Streaming SSE & Observabilité Prometheus
"""

import copy
from contextlib import asynccontextmanager
from typing import Any

import httpx
import redis.asyncio as aioredis
from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.database import TenantContextMiddleware, engine
from app.core.metrics import get_latest_metrics, update_service_health
from app.models.chat import SSEStreamEvent, StructuredErrorDTO
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel
from pydantic.json_schema import models_json_schema
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


class RootStatusResponse(BaseModel):
    """Réponse typée du endpoint racine /."""
    app: str
    status: str
    version: str
    environment: str


class HealthCheckResponse(BaseModel):
    """Réponse typée de vérification dynamique des 4 briques socles."""
    status: str
    services: dict[str, str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Démarrage de l'application
    update_service_health("fastapi", True)
    yield
    # Arrêt propre
    update_service_health("fastapi", False)


app = FastAPI(
    title="RAGTIME API",
    description="Plateforme RAG Souveraine & On-Premise (Beat & Pgvector)",
    version="1.0.0",
    lifespan=lifespan,
)

# Enregistrement des middlewares
app.add_middleware(TenantContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Branchement des routeurs applicatifs
app.include_router(api_v1_router)


def generate_openapi_schema() -> dict[str, Any]:
    """
    Génère le schéma officiel OpenAPI 3.1.0 RAGTIME en intégrant les DTOs SSE
    et les contrats d'erreur structurés (Single Source of Truth / TNR-01).
    """
    if app.openapi_schema is not None:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    components = openapi_schema.setdefault("components", {})
    schemas = components.setdefault("schemas", {})

    _, extra_top_schema = models_json_schema(
        [(SSEStreamEvent, "validation"), (StructuredErrorDTO, "validation")],
        ref_template="#/components/schemas/{model}",
    )
    for model_name, model_schema in extra_top_schema.get("$defs", {}).items():
        schemas.setdefault(model_name, model_schema)

    if "paths" in openapi_schema:
        openapi_schema["paths"] = dict(sorted(openapi_schema["paths"].items()))
    components["schemas"] = dict(sorted(schemas.items()))

    app.openapi_schema = openapi_schema
    return openapi_schema


app.openapi = generate_openapi_schema  # type: ignore[method-assign]


def _strip_framework_cosmetics(node: Any) -> Any:
    """Supprime uniquement les métadonnées cosmétiques variant selon les versions patch FastAPI/Pydantic."""
    if isinstance(node, dict):
        cleaned: dict[str, Any] = {}
        is_binary_upload = node.get("format") == "binary"
        is_decimal_str_pattern = (
            node.get("type") == "string"
            and isinstance(node.get("pattern"), str)
            and node["pattern"].startswith("^(?!^[-+.]*$)")
        )
        for key, val in node.items():
            if is_binary_upload and key == "contentMediaType":
                continue
            if is_decimal_str_pattern and key == "pattern":
                continue
            cleaned[key] = _strip_framework_cosmetics(val)
        return cleaned
    if isinstance(node, list):
        return [_strip_framework_cosmetics(item) for item in node]
    return node


def normalize_openapi_for_contract_diff(schema: dict[str, Any]) -> dict[str, Any]:
    """
    Normalise un schéma OpenAPI pour la comparaison de contrat binaire TNR-01
    entre environnements dev (Python 3.13) et CI (Python 3.12) sans masquer aucune
    régression fonctionnelle (routes, méthodes, DTOs, types ou champs requis).
    """
    normalized = copy.deepcopy(schema)
    schemas = normalized.get("components", {}).get("schemas", {})

    validation_err = schemas.get("ValidationError")
    if isinstance(validation_err, dict):
        props = validation_err.get("properties")
        if isinstance(props, dict):
            props.pop("input", None)
            props.pop("ctx", None)

    if schemas:
        normalized["components"]["schemas"] = _strip_framework_cosmetics(schemas)
    return normalized


@app.get("/", response_model=RootStatusResponse)
async def root() -> RootStatusResponse:
    return RootStatusResponse(
        app="RAGTIME",
        status="operational",
        version="1.0.0",
        environment=settings.RAGTIME_ENV,
    )


@app.get("/health", response_model=HealthCheckResponse)
async def health_check() -> HealthCheckResponse:
    """Vérification dynamique de l'état de santé effectif des 4 briques socles."""
    services = {
        "fastapi": "healthy",
        "postgres_pgvector": "unreachable",
        "redis_arq": "unreachable",
        "ollama_engine": "unreachable",
    }
    
    # 1. Probe Ollama
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            res = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if res.status_code == 200:
                services["ollama_engine"] = "healthy"
                update_service_health("ollama_engine", True)
            else:
                services["ollama_engine"] = "degraded"
                update_service_health("ollama_engine", False)
    except (httpx.HTTPError, OSError):
        services["ollama_engine"] = "unreachable"
        update_service_health("ollama_engine", False)

    # 2. Probe PostgreSQL + pgvector
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1;"))
        services["postgres_pgvector"] = "healthy"
        update_service_health("postgres_pgvector", True)
    except (SQLAlchemyError, OSError):
        services["postgres_pgvector"] = "unreachable"
        update_service_health("postgres_pgvector", False)

    # 3. Probe Redis
    try:
        r_client = aioredis.from_url(settings.REDIS_URL, socket_timeout=2.0)
        pong = await r_client.ping()
        if pong:
            services["redis_arq"] = "healthy"
            update_service_health("redis_arq", True)
        else:
            services["redis_arq"] = "degraded"
            update_service_health("redis_arq", False)
        await r_client.aclose()
    except (aioredis.RedisError, OSError):
        services["redis_arq"] = "unreachable"
        update_service_health("redis_arq", False)

    all_healthy = all(status == "healthy" for status in services.values())
    return HealthCheckResponse(
        status="healthy" if all_healthy else "degraded",
        services=services,
    )


@app.get("/metrics")
async def prometheus_metrics():
    """Endpoint standard de scraping Prometheus."""
    metrics_data, content_type = get_latest_metrics()
    return Response(content=metrics_data, media_type=content_type)
