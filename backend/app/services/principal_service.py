"""Validation des principals, memberships et conversations.

Le store PostgreSQL est utilisé hors démo. Le store de démo est réservé aux
environnements de développement/test avec un mot de passe de démo explicite.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, replace
from typing import TypedDict

from app.core.config import settings
from app.core.database import async_session_factory
from app.core.security import get_password_hash, verify_password
from app.models.security import AppUser, Conversation, TenantMembership
from app.models.tenants import Tenant
from sqlalchemy import select


class PrincipalError(Exception):
    status_code = 403


class AuthenticationError(PrincipalError):
    status_code = 401


class AuthorizationError(PrincipalError):
    status_code = 403


class AmbiguousTenantError(PrincipalError):
    status_code = 400


class ConversationNotFoundError(PrincipalError):
    status_code = 404


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    role: str
    tenant_id: uuid.UUID | None = None
    tenant_ids: tuple[uuid.UUID, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {
            "sub": self.user_id,
            "user_id": self.user_id,
            "username": self.username,
            "role": self.role,
            "tenant_id": str(self.tenant_id) if self.tenant_id else None,
            "tenant_ids": [str(tenant_id) for tenant_id in self.tenant_ids],
        }


class BasePrincipalStore:
    def select_tenant(
        self,
        principal: Principal,
        requested_tenant_id: uuid.UUID | None = None,
    ) -> Principal:
        """Sélectionne un tenant seulement parmi les memberships actives validées."""
        if requested_tenant_id is not None:
            if requested_tenant_id not in principal.tenant_ids:
                raise AuthorizationError("Tenant non autorisé pour ce principal")
        else:
            if not principal.tenant_ids:
                raise AuthorizationError("Aucune membership active")
            if len(principal.tenant_ids) > 1:
                raise AmbiguousTenantError("Un tenant doit être sélectionné")
            requested_tenant_id = principal.tenant_ids[0]
        return replace(principal, tenant_id=requested_tenant_id)


class MockUser(TypedDict):
    id: str
    username: str
    hashed_password: str | None
    role: str
    tenant_id: str


_DEMO_PASSWORD = os.getenv("RAGTIME_DEMO_PASSWORD", "")
DEFAULT_TEST_HASH = get_password_hash(_DEMO_PASSWORD) if _DEMO_PASSWORD else None

MOCK_USERS_DB: dict[str, MockUser] = {
    "admin@ragtime.local": {
        "id": "00000000-0000-0000-0000-000000000101",
        "username": "admin@ragtime.local",
        "hashed_password": DEFAULT_TEST_HASH,
        "role": "admin",
        "tenant_id": "00000000-0000-0000-0000-000000000001",
    },
    "auditeur@ragtime.local": {
        "id": "00000000-0000-0000-0000-000000000102",
        "username": "auditeur@ragtime.local",
        "hashed_password": DEFAULT_TEST_HASH,
        "role": "auditor",
        "tenant_id": "00000000-0000-0000-0000-000000000001",
    },
}


class DemoPrincipalStore(BasePrincipalStore):
    """Store de démonstration isolé, jamais utilisé en production."""

    def __init__(
        self,
        users: dict[str, MockUser] | None = None,
        active_tenants: set[uuid.UUID] | None = None,
    ) -> None:
        self.users = users if users is not None else MOCK_USERS_DB
        self.active_tenants = active_tenants
        self.memberships = {
            user["id"]: {uuid.UUID(user["tenant_id"])} for user in self.users.values()
        }
        self.conversations: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}

    def _find_user(self, subject: str, username: str | None = None) -> MockUser | None:
        for user in self.users.values():
            if user["id"] == subject and (username is None or user["username"] == username):
                return user
        return None

    def _principal_for_user(self, user: MockUser) -> Principal:
        tenant_ids = tuple(self.memberships.get(user["id"], set()))
        if self.active_tenants is not None:
            tenant_ids = tuple(tenant_id for tenant_id in tenant_ids if tenant_id in self.active_tenants)
        return Principal(
            user_id=user["id"],
            username=user["username"],
            role=user["role"],
            tenant_ids=tenant_ids,
        )

    async def load_principal(self, subject: str, username: str | None = None) -> Principal:
        user = self._find_user(subject, username)
        if user is None or not user["hashed_password"]:
            raise AuthenticationError("Principal invalide")
        return self._principal_for_user(user)

    async def authenticate(
        self,
        username: str,
        password: str,
        requested_tenant_id: uuid.UUID | None = None,
    ) -> Principal:
        user = self.users.get(username)
        if (
            user is None
            or not user["hashed_password"]
            or not verify_password(password, user["hashed_password"])
        ):
            raise AuthenticationError("Identifiants invalides")
        return self.select_tenant(self._principal_for_user(user), requested_tenant_id)

    async def create_conversation(self, conversation_id: uuid.UUID, principal: Principal) -> None:
        if principal.tenant_id is None:
            raise AuthorizationError("Tenant non sélectionné")
        self.conversations[conversation_id] = (principal.tenant_id, principal.user_id)

    async def get_conversation(self, conversation_id: uuid.UUID, principal: Principal) -> None:
        expected = (principal.tenant_id, principal.user_id)
        if self.conversations.get(conversation_id) != expected:
            raise ConversationNotFoundError("Conversation introuvable ou non autorisée")

    async def add_membership(self, principal: Principal, tenant_id: uuid.UUID) -> None:
        self.memberships.setdefault(principal.user_id, set()).add(tenant_id)

    async def remove_membership(self, principal: Principal, tenant_id: uuid.UUID) -> None:
        self.memberships.get(principal.user_id, set()).discard(tenant_id)
        for conversation_id, (conversation_tenant_id, _) in list(self.conversations.items()):
            if conversation_tenant_id == tenant_id:
                del self.conversations[conversation_id]


class DatabasePrincipalStore(BasePrincipalStore):
    async def _tenant_ids(self, session, user_id: uuid.UUID) -> tuple[uuid.UUID, ...]:
        rows = (
            await session.execute(
                select(TenantMembership.tenant_id)
                .join(Tenant, Tenant.id == TenantMembership.tenant_id)
                .where(
                    TenantMembership.user_id == user_id,
                    TenantMembership.is_active.is_(True),
                    Tenant.is_active.is_(True),
                )
            )
        ).scalars().all()
        return tuple(rows)

    async def load_principal(self, subject: str, username: str | None = None) -> Principal:
        try:
            user_id = uuid.UUID(str(subject))
        except (ValueError, TypeError) as exc:
            raise AuthenticationError("Principal invalide") from exc
        async with async_session_factory() as session:
            user = (
                await session.execute(select(AppUser).where(AppUser.id == user_id))
            ).scalar_one_or_none()
            if user is None or not user.is_active:
                raise AuthenticationError("Principal invalide")
            if username is not None and user.username != username:
                raise AuthenticationError("Principal invalide")
            return Principal(
                user_id=str(user.id),
                username=user.username,
                role=user.role,
                tenant_ids=await self._tenant_ids(session, user.id),
            )

    async def authenticate(
        self,
        username: str,
        password: str,
        requested_tenant_id: uuid.UUID | None = None,
    ) -> Principal:
        async with async_session_factory() as session:
            user = (
                await session.execute(select(AppUser).where(AppUser.username == username))
            ).scalar_one_or_none()
            if (
                user is None
                or not user.is_active
                or not verify_password(password, user.hashed_password)
            ):
                raise AuthenticationError("Identifiants invalides")
            principal = Principal(
                user_id=str(user.id),
                username=user.username,
                role=user.role,
                tenant_ids=await self._tenant_ids(session, user.id),
            )
        return self.select_tenant(principal, requested_tenant_id)

    async def create_conversation(self, conversation_id: uuid.UUID, principal: Principal) -> None:
        if principal.tenant_id is None:
            raise AuthorizationError("Tenant non sélectionné")
        try:
            owner_user_id = uuid.UUID(principal.user_id)
        except ValueError as exc:
            raise AuthorizationError("Principal invalide") from exc
        async with async_session_factory() as session:
            session.add(
                Conversation(
                    id=conversation_id,
                    tenant_id=principal.tenant_id,
                    owner_user_id=owner_user_id,
                )
            )
            await session.commit()

    async def get_conversation(self, conversation_id: uuid.UUID, principal: Principal) -> None:
        async with async_session_factory() as session:
            conversation = (
                await session.execute(select(Conversation).where(Conversation.id == conversation_id))
            ).scalar_one_or_none()
        if (
            conversation is None
            or conversation.tenant_id != principal.tenant_id
            or str(conversation.owner_user_id) != principal.user_id
        ):
            raise ConversationNotFoundError("Conversation introuvable ou non autorisée")

    async def add_membership(self, principal: Principal, tenant_id: uuid.UUID) -> None:
        try:
            user_id = uuid.UUID(principal.user_id)
        except ValueError as exc:
            raise AuthorizationError("Principal invalide") from exc
        async with async_session_factory() as session:
            existing = (
                await session.execute(
                    select(TenantMembership).where(
                        TenantMembership.user_id == user_id,
                        TenantMembership.tenant_id == tenant_id,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                session.add(TenantMembership(user_id=user_id, tenant_id=tenant_id, is_active=True))
            elif not existing.is_active:
                existing.is_active = True
                session.add(existing)
            await session.commit()

    async def remove_membership(self, principal: Principal, tenant_id: uuid.UUID) -> None:
        try:
            user_id = uuid.UUID(principal.user_id)
        except ValueError as exc:
            raise AuthorizationError("Principal invalide") from exc
        async with async_session_factory() as session:
            membership = (
                await session.execute(
                    select(TenantMembership).where(
                        TenantMembership.user_id == user_id,
                        TenantMembership.tenant_id == tenant_id,
                    )
                )
            ).scalar_one_or_none()
            if membership is not None:
                await session.delete(membership)
                await session.commit()


demo_principal_store = DemoPrincipalStore()
database_principal_store = DatabasePrincipalStore()


def get_principal_store() -> BasePrincipalStore:
    """Choisit le store de démo uniquement hors production avec démo explicitement activée."""
    if settings.RAGTIME_ENV.lower() in {"development", "test", "testing"} and os.getenv(
        "RAGTIME_DEMO_PASSWORD"
    ):
        return demo_principal_store
    return database_principal_store
