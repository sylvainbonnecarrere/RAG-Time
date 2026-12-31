"""Gestion des tenants avec principal, memberships et RBAC documenté."""

import uuid

from app.api.deps import authorize_tenant, get_current_principal, require_admin
from app.core.database import get_db_session, get_tenant_session
from app.models.tenants import Tenant, TenantCreate, TenantRead, TenantUpdate
from app.services.preset_service import default_preset_service
from app.services.principal_service import Principal, PrincipalError, get_principal_store
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/tenants", tags=["Tenants"])


async def _get_authorized_tenant(
    session: AsyncSession,
    request: Request,
    principal: Principal,
    tenant_id: uuid.UUID,
) -> Tenant:
    """Administration globale pour admin ; membership pour les autres rôles."""
    if principal.role != "admin":
        await authorize_tenant(request, principal, tenant_id)
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Espace de travail introuvable.")
    if not tenant.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant inactif")
    return tenant


@router.get("", response_model=list[TenantRead])
async def list_tenants(
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db_session),
):
    if principal.role == "admin":
        stmt = select(Tenant).where(Tenant.is_active.is_(True)).order_by(Tenant.created_at.asc())
    else:
        if not principal.tenant_ids:
            return []
        stmt = (
            select(Tenant)
            .where(Tenant.id.in_(principal.tenant_ids), Tenant.is_active.is_(True))
            .order_by(Tenant.created_at.asc())
        )
    result = await session.execute(stmt)
    return result.scalars().all()


@router.post("", response_model=TenantRead, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    tenant_in: TenantCreate,
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    existing = await session.execute(select(Tenant).where(Tenant.slug == tenant_in.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Un domaine avec le slug '{tenant_in.slug}' existe déjà.",
        )

    new_tenant = Tenant(
        name=tenant_in.name,
        slug=tenant_in.slug,
        category=tenant_in.category,
        description=tenant_in.description,
        system_prompt=tenant_in.system_prompt,
        is_active=tenant_in.is_active,
    )
    session.add(new_tenant)
    await session.commit()
    await session.refresh(new_tenant)
    try:
        await get_principal_store().add_membership(principal, new_tenant.id)
    except PrincipalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    async with get_tenant_session(new_tenant.id) as tenant_sess:
        await default_preset_service.seed_factory_presets(tenant_sess, new_tenant.id)
    return new_tenant


@router.get("/{tenant_id}", response_model=TenantRead)
async def get_tenant(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db_session),
):
    return await _get_authorized_tenant(session, request, principal, tenant_id)


@router.put("/{tenant_id}", response_model=TenantRead)
async def update_tenant(
    tenant_id: uuid.UUID,
    tenant_in: TenantUpdate,
    request: Request,
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    tenant = await _get_authorized_tenant(session, request, principal, tenant_id)
    for field, value in tenant_in.model_dump(exclude_unset=True).items():
        setattr(tenant, field, value)
    session.add(tenant)
    await session.commit()
    await session.refresh(tenant)
    return tenant


@router.delete("/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tenant(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    await _get_authorized_tenant(session, request, principal, tenant_id)
    total_tenants = (await session.execute(select(func.count(Tenant.id)))).scalar() or 0
    if total_tenants <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "CANNOT_DELETE_LAST_TENANT",
                "message": "Opération interdite (TNR-08) : Impossible de supprimer le dernier espace de travail souverain.",
            },
        )
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Espace de travail introuvable.")
    await session.delete(tenant)
    await session.commit()
    await get_principal_store().remove_membership(principal, tenant_id)
