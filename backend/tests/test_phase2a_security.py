"""Tests de non-régression phase 2A — SQL fail-closed et identifiants."""

import re
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.core import database
from app.services.chat_stream_service import ChatStreamRequest, ChatStreamService
from app.services.principal_service import Principal
from sqlalchemy.exc import SQLAlchemyError


class FakeSession:
    def __init__(self, fail_on: str | None = None):
        self.fail_on = fail_on
        self.calls: list[str] = []
        self.invalidated = False
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    async def execute(self, statement, params=None):
        sql = str(statement)
        self.calls.append(sql)
        if self.fail_on and self.fail_on in sql:
            raise SQLAlchemyError("forced test failure")

    async def invalidate(self):
        self.invalidated = True

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def close(self):
        self.closed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.asyncio
async def test_set_role_error_is_not_ignored():
    session = FakeSession(fail_on="SET ROLE")
    with pytest.raises(SQLAlchemyError):
        await database.set_tenant_context(session, uuid.uuid4())
    assert not any("set_config" in sql for sql in session.calls)


@pytest.mark.asyncio
async def test_set_config_error_is_propagated():
    session = FakeSession(fail_on="set_config")
    with pytest.raises(SQLAlchemyError):
        await database.set_tenant_context(session, uuid.uuid4())


@pytest.mark.asyncio
async def test_reset_error_invalidates_connection():
    session = FakeSession(fail_on="RESET ROLE")
    with pytest.raises(SQLAlchemyError):
        await database.reset_tenant_context(session)
    assert session.invalidated


@pytest.mark.asyncio
async def test_tenant_session_reset_failure_invalidates_connection(monkeypatch):
    session = FakeSession(fail_on="RESET ROLE")
    monkeypatch.setattr(database, "async_session_factory", lambda: session)
    with pytest.raises(SQLAlchemyError):
        async with database.get_tenant_session(uuid.uuid4()):
            pass
    assert session.invalidated


def test_role_definition_has_no_hardcoded_login_password():
    root = Path(__file__).resolve().parents[2]
    for name in (
        "alembic/versions/001_initial_schema_rls_freeze.py",
        "scripts/setup_app_role.py",
        "docker/postgres/init.sql",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert not re.search(r"CREATE ROLE[^;]*\bLOGIN\s+PASSWORD\b", text, re.IGNORECASE | re.DOTALL), name
        assert "ALTER ROLE ragtime_app WITH NOLOGIN NOSUPERUSER NOBYPASSRLS" in text, name


def test_principal_tables_are_revoked_after_global_grants():
    root = Path(__file__).resolve().parents[2]
    principal_tables = ("app_users", "tenant_memberships", "conversations")
    for name in ("docker/postgres/init.sql", "scripts/setup_app_role.py"):
        text = (root / name).read_text(encoding="utf-8")
        last_global_grant = text.rfind("GRANT ALL PRIVILEGES ON ALL TABLES")
        for table in principal_tables:
            revoke = text.rfind(f"REVOKE ALL ON {table}")
            assert revoke > last_global_grant, (name, table)
    for name in (
        "alembic/versions/001_initial_schema_rls_freeze.py",
        "alembic/versions/002_security_principal.py",
    ):
        text = (root / name).read_text(encoding="utf-8")
        for table in principal_tables:
            assert f"REVOKE ALL ON {table}" in text, (name, table)


def test_application_login_is_noinherit_and_secrets_are_required():
    root = Path(__file__).resolve().parents[2]
    for name in (
        "alembic/versions/002_security_principal.py",
        "scripts/setup_app_role.py",
        "docker/postgres/99-provision-login.sh",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert "ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT" in text, name
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    assert "RAGTIME_DB_PASSWORD:?" in compose
    assert "ragtime_login:${RAGTIME_DB_PASSWORD:?" in compose
    env_example = (root / ".env.example").read_text(encoding="utf-8")
    assert "BOOTSTRAP_DATABASE_URL=" in env_example
    assert "POSTGRES_PASSWORD=\n" in env_example
    assert "RAGTIME_DB_PASSWORD=\n" in env_example
    assert "DATABASE_URL=\n" in env_example
    assert "BOOTSTRAP_DATABASE_URL=\n" in env_example
    setup_script = (root / "install/setup.ps1").read_text(encoding="utf-8")
    assert "(?m)^RAGTIME_DB_PASSWORD=" in setup_script
    assert "(?m)^BOOTSTRAP_DATABASE_URL=" in setup_script


def test_backup_scripts_require_environment_password():
    root = Path(__file__).resolve().parents[2]
    for name in ("scripts/backup_pgvector.sh", "scripts/restore_pgvector.sh"):
        text = (root / name).read_text(encoding="utf-8")
        assert 'PGPASSWORD="${POSTGRES_PASSWORD:?' in text, name
        assert 'PGPASSWORD="${POSTGRES_PASSWORD:-' not in text, name
        assert text.count('PGPASSWORD="${POSTGRES_PASSWORD:?') == (2 if name.endswith("restore_pgvector.sh") else 1), name


@pytest.mark.asyncio
async def test_chat_reset_failure_invalidates_session(monkeypatch):
    session = FakeSession()
    service = ChatStreamService.__new__(ChatStreamService)

    async def domain_not_ready(session, tenant_id):
        return SimpleNamespace(
            allowed=False,
            status="empty",
            error_code="ERR_EMPTY_DOMAIN",
            action="block",
            message_user_safe="Domaine vide",
        )

    async def no_context(session, tenant_id):
        return None

    async def fail_reset(session):
        raise SQLAlchemyError("forced reset failure")

    service._guardrail = SimpleNamespace(check_domain_readiness=domain_not_ready)
    monkeypatch.setattr(
        "app.services.chat_stream_service.async_session_factory", lambda: session
    )
    monkeypatch.setattr("app.services.chat_stream_service.set_tenant_context", no_context)
    monkeypatch.setattr("app.services.chat_stream_service.reset_tenant_context", fail_reset)

    tenant_id = uuid.uuid4()
    principal = Principal(
        user_id=str(uuid.uuid4()),
        username="test@example.invalid",
        role="user",
        tenant_id=tenant_id,
        tenant_ids=(tenant_id,),
    )
    with pytest.raises(SQLAlchemyError):
        async for _ in service.stream_chat(
            ChatStreamRequest(query="test", tenant_id=tenant_id),
            principal=principal,
        ):
            pass

    assert session.invalidated
    assert session.closed
