"""Dépendances d'authentification et d'autorisation des principals."""

import uuid
from collections.abc import Callable
from typing import Annotated, Any

from app.core.security import COOKIE_NAME, decode_access_token
from app.services.principal_service import (
    AuthorizationError,
    Principal,
    PrincipalError,
    get_principal_store,
)
from fastapi import Depends, HTTPException, Query, Request, status


def _request_token(request: Request) -> str | None:
    """Accepte uniquement le cookie HTTP-Only ; jamais le header Bearer."""
    return request.cookies.get(COOKIE_NAME)


def _header_tenant_id(request: Request) -> uuid.UUID | None:
    value = request.headers.get("X-Tenant-ID")
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid tenant UUID in X-Tenant-ID header",
        ) from exc


def _http_error(exc: PrincipalError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc) or "Accès non autorisé")


async def get_current_principal(request: Request) -> Principal:
    """Charge le principal et impose le tenant signé dans le JWT.

    Le header X-Tenant-ID ne sélectionne jamais un tenant : il doit seulement
    être concordant avec le tenant du JWT. Sans tenant dans le JWT, un seul
    tenant de membership actif peut être déduit ; plusieurs tenants restent
    ambigus et sont refusés.
    """
    token = _request_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session non authentifiée. Cookie de session absent.",
        )
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalide ou expirée.",
        )

    store = get_principal_store()
    try:
        principal = await store.load_principal(str(payload["sub"]), payload.get("username"))
        token_tenant_id = None
        if payload.get("tenant_id") is not None:
            try:
                token_tenant_id = uuid.UUID(str(payload["tenant_id"]))
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session invalide ou expirée.",
                ) from exc

        if token_tenant_id is None:
            # Ne jamais utiliser le header pour lever une ambiguïté.
            principal = store.select_tenant(principal)
            token_tenant_id = principal.tenant_id
        elif token_tenant_id not in principal.tenant_ids:
            raise AuthorizationError("Tenant du JWT non autorisé pour ce principal")

        header_tenant_id = _header_tenant_id(request)
        if header_tenant_id is not None and header_tenant_id != token_tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-tenant request forbidden",
            )
        return store.select_tenant(principal, token_tenant_id)
    except PrincipalError as exc:
        raise _http_error(exc) from exc


async def get_current_user(request: Request) -> dict[str, Any]:
    """Conserve le contrat dict utilisé par `/auth/me`."""
    return (await get_current_principal(request)).as_dict()


async def authorize_tenant(
    request: Request,
    principal: Principal,
    requested_tenant_id: uuid.UUID | None = None,
) -> Principal:
    """Exige la concordance du JWT, du header et du tenant demandé.

    Le principal doit déjà avoir un tenant sélectionné par
    ``get_current_principal``. Aucun paramètre de route, de query ou de payload
    ne peut le remplacer.
    """
    store = get_principal_store()
    try:
        if principal.tenant_id is None:
            principal = store.select_tenant(principal)
        if principal.tenant_id is None or principal.tenant_id not in principal.tenant_ids:
            raise AuthorizationError("Tenant du principal non autorisé")
    except PrincipalError as exc:
        raise _http_error(exc) from exc

    header_tenant_id = _header_tenant_id(request)
    for candidate in (requested_tenant_id, header_tenant_id):
        if candidate is not None and candidate != principal.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-tenant request forbidden",
            )
    return principal


async def authorize_path_tenant(
    request: Request,
    tenant_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
) -> None:
    """Dependency de routeur pour les routes ``/tenants/{tenant_id}/...``."""
    await authorize_tenant(request, principal, tenant_id)


async def authorize_flat_tenant(
    request: Request,
    tenant_id: Annotated[uuid.UUID | None, Query()] = None,
    principal: Principal = Depends(get_current_principal),
) -> None:
    """Dependency de routeur pour les routes directes sans path tenant."""
    await authorize_tenant(request, principal, tenant_id)


def require_role(*allowed_roles: str) -> Callable:
    """Conserve le modèle RBAC documenté, sans créer de nouveaux rôles."""

    async def dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Role insuffisant",
            )
        return principal

    return dependency


require_admin = require_role("admin")
