"""
RAGTIME Backend API — Endpoints de Gestion des Presets RAG (US-BACK-10)
Supporte les routes hiérarchiques /api/v1/tenants/{id}/presets/* et les routes directes /api/v1/presets/*.
Garantit l'immutabilité scellée (TNR-18), la révision v+1 (TNR-05) et les invariants de chunking (TNR-28).
"""

import uuid
from typing import Annotated

from app.api.deps import (
    authorize_flat_tenant,
    authorize_path_tenant,
    authorize_tenant,
    get_current_principal,
)
from app.core.database import get_tenant_session
from app.models.presets import (
    RagPreset,
    RagPresetCreate,
    RagPresetRead,
    RagPresetUpdate,
    RagPresetVersionCreate,
)
from app.services.preset_service import default_preset_service
from app.services.principal_service import Principal
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

# Routeur pour les routes hiérarchiques sous /tenants/{tenant_id}/presets
router = APIRouter(
    prefix="/tenants/{tenant_id}/presets",
    tags=["Presets RAG (Hiérarchique)"],
    dependencies=[Depends(authorize_path_tenant)],
)

# Routeur complémentaire pour les routes directes sous /presets (compatibilité apiClient.ts)
flat_router = APIRouter(
    prefix="/presets",
    tags=["Presets RAG (Direct)"],
    dependencies=[Depends(authorize_flat_tenant)],
)


# ============================================================================
# 1. ROUTES HIÉRARCHIQUES : /api/v1/tenants/{tenant_id}/presets/*
# ============================================================================

@router.get("", response_model=list[RagPresetRead], summary="Lister les presets d'un domaine")
async def list_presets_for_tenant(tenant_id: uuid.UUID) -> list[RagPreset]:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.list_presets(session, tenant_id)


@router.get("/active", response_model=RagPresetRead, summary="Récupérer le preset actif d'un domaine")
async def get_active_preset_for_tenant(tenant_id: uuid.UUID) -> RagPreset:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.get_active_preset(session, tenant_id)


@router.post("", response_model=RagPresetRead, status_code=status.HTTP_201_CREATED, summary="Créer un preset nommé")
async def create_preset_for_tenant(tenant_id: uuid.UUID, preset_in: RagPresetCreate) -> RagPreset:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.create_preset(session, tenant_id, preset_in)


@router.get("/{preset_id}", response_model=RagPresetRead, summary="Consulter un preset spécifique")
async def get_preset_for_tenant(tenant_id: uuid.UUID, preset_id: uuid.UUID) -> RagPreset:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.get_preset(session, tenant_id, preset_id)


@router.put("/{preset_id}", response_model=RagPresetRead, summary="Mettre à jour un preset (TNR-18 & TNR-28)")
async def update_preset_for_tenant(
    tenant_id: uuid.UUID,
    preset_id: uuid.UUID,
    preset_in: RagPresetUpdate,
) -> RagPreset:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.update_preset(session, tenant_id, preset_id, preset_in)


@router.put("/{preset_id}/set-default", response_model=RagPresetRead, summary="Désigner le preset par défaut")
async def set_default_preset_for_tenant(tenant_id: uuid.UUID, preset_id: uuid.UUID) -> RagPreset:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.set_default_preset(session, tenant_id, preset_id)


@router.post("/{preset_id}/version", response_model=RagPresetRead, status_code=status.HTTP_201_CREATED, summary="Créer une version v+1 immuable (TNR-05)")
async def create_preset_version_for_tenant(
    tenant_id: uuid.UUID,
    preset_id: uuid.UUID,
    version_in: RagPresetVersionCreate,
) -> RagPreset:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.create_new_version(session, tenant_id, preset_id, version_in)


@router.delete("/{preset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Supprimer un preset")
async def delete_preset_for_tenant(tenant_id: uuid.UUID, preset_id: uuid.UUID) -> None:
    async with get_tenant_session(tenant_id) as session:
        await default_preset_service.delete_preset(session, tenant_id, preset_id)


@router.post("/reset-factory", response_model=list[RagPresetRead], summary="Rétablir les presets d'usine")
async def reset_factory_presets_for_tenant(tenant_id: uuid.UUID) -> list[RagPreset]:
    async with get_tenant_session(tenant_id) as session:
        return await default_preset_service.reset_to_factory_presets(session, tenant_id)


# ============================================================================
# 2. ROUTES DIRECTES : /api/v1/presets/* (Compatibilité apiClient.ts)
# ============================================================================

def _resolve_tenant_for_preset(
    x_tenant_id: Annotated[str | None, Header(alias="X-Tenant-ID")] = None,
    tenant_id: Annotated[uuid.UUID | None, Query()] = None,
) -> uuid.UUID:
    """
    Extrait le tenant_id pour les routes directes /api/v1/presets/* sans jamais contourner la RLS :
    priorité au query param tenant_id, puis au header X-Tenant-ID (injecté par FetchApiClient).
    """
    if tenant_id:
        return tenant_id
    if x_tenant_id:
        try:
            return uuid.UUID(x_tenant_id)
        except ValueError as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="En-tête X-Tenant-ID invalide (UUID attendu).",
            ) from err

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Le contexte tenant (header X-Tenant-ID ou paramètre tenant_id) est requis sous isolation RLS.",
    )


ResolvedTenantDep = Annotated[uuid.UUID, Depends(_resolve_tenant_for_preset)]


@flat_router.get("", response_model=list[RagPresetRead], summary="Lister les presets (query tenant_id)")
async def list_presets_flat(resolved_tenant: ResolvedTenantDep) -> list[RagPreset]:
    async with get_tenant_session(resolved_tenant) as session:
        return await default_preset_service.list_presets(session, resolved_tenant)


@flat_router.get("/active", response_model=RagPresetRead, summary="Récupérer le preset actif (query tenant_id)")
async def get_active_preset_flat(resolved_tenant: ResolvedTenantDep) -> RagPreset:
    async with get_tenant_session(resolved_tenant) as session:
        return await default_preset_service.get_active_preset(session, resolved_tenant)


@flat_router.post("", response_model=RagPresetRead, status_code=status.HTTP_201_CREATED, summary="Créer un preset")
async def create_preset_flat(
    preset_in: RagPresetCreate,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    x_tenant_id: Annotated[str | None, Header(alias="X-Tenant-ID")] = None,
    tenant_id: Annotated[uuid.UUID | None, Query()] = None,
) -> RagPreset:
    if preset_in.tenant_id is not None:
        await authorize_tenant(request, principal, preset_in.tenant_id)
    resolved_tenant = _resolve_tenant_for_preset(x_tenant_id, preset_in.tenant_id or tenant_id)
    async with get_tenant_session(resolved_tenant) as session:
        return await default_preset_service.create_preset(session, resolved_tenant, preset_in)


@flat_router.get("/{preset_id}", response_model=RagPresetRead, summary="Consulter un preset par ID")
async def get_preset_flat(
    preset_id: uuid.UUID,
    resolved_tenant: ResolvedTenantDep,
) -> RagPreset:
    async with get_tenant_session(resolved_tenant) as tenant_sess:
        return await default_preset_service.get_preset(tenant_sess, resolved_tenant, preset_id)


@flat_router.put("/{preset_id}", response_model=RagPresetRead, summary="Mettre à jour un preset (TNR-18)")
async def update_preset_flat(
    preset_id: uuid.UUID,
    preset_in: RagPresetUpdate,
    resolved_tenant: ResolvedTenantDep,
) -> RagPreset:
    async with get_tenant_session(resolved_tenant) as tenant_sess:
        return await default_preset_service.update_preset(tenant_sess, resolved_tenant, preset_id, preset_in)


@flat_router.post("/{preset_id}/activate", response_model=RagPresetRead, summary="Activer un preset (alias)")
async def activate_preset_flat(
    preset_id: uuid.UUID,
    resolved_tenant: ResolvedTenantDep,
) -> RagPreset:
    async with get_tenant_session(resolved_tenant) as tenant_sess:
        return await default_preset_service.set_default_preset(tenant_sess, resolved_tenant, preset_id)


@flat_router.post("/{preset_id}/version", response_model=RagPresetRead, status_code=status.HTTP_201_CREATED, summary="Créer version v+1 (alias)")
async def create_preset_version_flat(
    preset_id: uuid.UUID,
    version_in: RagPresetVersionCreate,
    resolved_tenant: ResolvedTenantDep,
) -> RagPreset:
    async with get_tenant_session(resolved_tenant) as tenant_sess:
        return await default_preset_service.create_new_version(tenant_sess, resolved_tenant, preset_id, version_in)


@flat_router.delete("/{preset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Supprimer un preset")
async def delete_preset_flat(
    preset_id: uuid.UUID,
    resolved_tenant: ResolvedTenantDep,
) -> None:
    async with get_tenant_session(resolved_tenant) as tenant_sess:
        await default_preset_service.delete_preset(tenant_sess, resolved_tenant, preset_id)
