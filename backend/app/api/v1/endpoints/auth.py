"""Endpoints d'authentification et de session JWT."""

import uuid
from typing import Any

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import (
    COOKIE_HTTPONLY,
    COOKIE_NAME,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    create_access_token,
)
from app.services.principal_service import (
    AuthenticationError,
    PrincipalError,
    get_principal_store,
)
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/auth", tags=["Authentification"])


class LoginRequest(BaseModel):
    username: str = Field(description="Nom d'utilisateur ou adresse email")
    password: str = Field(description="Mot de passe en clair")
    tenant_id: str | None = Field(
        default=None,
        description="Sélecteur optionnel parmi les memberships validées",
    )


class UserSessionResponse(BaseModel):
    status: str
    username: str
    role: str
    tenant_id: str | None = None


class LogoutResponse(BaseModel):
    status: str


class CurrentUserResponse(BaseModel):
    authenticated: bool
    user_id: str | None = None
    username: str | None = None
    role: str | None = None
    tenant_id: str | None = None


@router.post("/login", response_model=UserSessionResponse)
async def login(login_data: LoginRequest, response: Response):
    """Authentifie l'utilisateur et dérive le tenant de ses memberships actives."""
    requested_tenant_id = None
    if login_data.tenant_id:
        try:
            requested_tenant_id = uuid.UUID(login_data.tenant_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tenant invalide.",
            ) from exc

    try:
        principal = await get_principal_store().authenticate(
            login_data.username,
            login_data.password,
            requested_tenant_id,
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides.",
        ) from exc
    except PrincipalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    if principal.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Un tenant doit être sélectionné.",
        )
    token_payload = {
        "sub": principal.user_id,
        "username": principal.username,
        "role": principal.role,
        "tenant_id": str(principal.tenant_id),
    }
    jwt_token = create_access_token(token_payload)
    response.set_cookie(
        key=COOKIE_NAME,
        value=jwt_token,
        max_age=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=COOKIE_HTTPONLY,
        samesite=COOKIE_SAMESITE,
        secure=COOKIE_SECURE,
        path="/",
    )
    return UserSessionResponse(
        status="authenticated",
        username=principal.username,
        role=principal.role,
        tenant_id=str(principal.tenant_id),
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(response: Response) -> LogoutResponse:
    response.delete_cookie(
        key=COOKIE_NAME,
        httponly=COOKIE_HTTPONLY,
        samesite=COOKIE_SAMESITE,
        secure=COOKIE_SECURE,
        path="/",
    )
    return LogoutResponse(status="logged_out")


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> CurrentUserResponse:
    return CurrentUserResponse(
        authenticated=True,
        user_id=current_user.get("sub"),
        username=current_user.get("username"),
        role=current_user.get("role"),
        tenant_id=current_user.get("tenant_id"),
    )
