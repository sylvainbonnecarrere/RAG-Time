"""Provisionne les rôles PostgreSQL sans afficher ni coder de secret."""

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings

ROLE_STATEMENTS = (
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'ragtime_app') THEN
            CREATE ROLE ragtime_app WITH NOLOGIN NOSUPERUSER NOBYPASSRLS;
        END IF;
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'ragtime_login') THEN
            CREATE ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT PASSWORD NULL;
        END IF;
    END;
    $$;
    """,
    "ALTER ROLE ragtime_app WITH NOLOGIN NOSUPERUSER NOBYPASSRLS;",
    "ALTER ROLE ragtime_app PASSWORD NULL;",
    "ALTER ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;",
    "GRANT CONNECT ON DATABASE ragtime_db TO ragtime_app;",
    "GRANT CONNECT ON DATABASE ragtime_db TO ragtime_login;",
    "GRANT ALL ON SCHEMA public TO ragtime_app;",
    "GRANT USAGE ON SCHEMA public TO ragtime_login;",
    "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO ragtime_app;",
    "GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO ragtime_app;",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO ragtime_app;",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO ragtime_app;",
    # Le bootstrap et le login applicatif peuvent assumer le rôle tenant.
    "GRANT ragtime_app TO ragtime;",
    "GRANT ragtime_app TO ragtime_login;",
    # Le login applicatif ne conserve que les tables d'administration exigées
    # par l'autorisation applicative ; il ne lit pas les données tenant directement.
    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ragtime_login;",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON app_users, tenant_memberships, conversations, tenants TO ragtime_login;",
    # Ces révocations doivent suivre tous les GRANT globaux.
    "REVOKE ALL ON app_users FROM ragtime_app;",
    "REVOKE ALL ON tenant_memberships FROM ragtime_app;",
    "REVOKE ALL ON conversations FROM ragtime_app;",
)


def _required_passwords() -> tuple[str, str]:
    app_password = os.environ.get("RAGTIME_DB_PASSWORD", "")
    bootstrap_password = os.environ.get("POSTGRES_PASSWORD", "")
    if not app_password:
        raise RuntimeError("RAGTIME_DB_PASSWORD est requis pour provisionner le login applicatif")
    if not bootstrap_password:
        raise RuntimeError("POSTGRES_PASSWORD est requis pour vérifier la séparation des secrets")
    if app_password == bootstrap_password:
        raise RuntimeError("RAGTIME_DB_PASSWORD et POSTGRES_PASSWORD doivent être distincts")
    return app_password, bootstrap_password


async def _set_app_password(connection, password: str) -> None:
    """Définit le mot de passe via une instruction dynamique sans le journaliser."""
    try:
        statement = await connection.scalar(
            text(
                "SELECT format('ALTER ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT PASSWORD %L', CAST(:password AS TEXT))"
            ),
            {"password": password},
        )
        if not statement:
            raise RuntimeError("Instruction de provision insuffisante")
        await connection.execute(text(statement))
    except Exception:  # noqa: BLE001 - le SQL dynamique peut contenir le secret
        # Ne pas propager une exception SQLAlchemy contenant le SQL dynamic.
        raise RuntimeError("Échec de la configuration du mot de passe applicatif") from None


async def main() -> None:
    app_password, _ = _required_passwords()
    if not settings.BOOTSTRAP_DATABASE_URL:
        raise RuntimeError("BOOTSTRAP_DATABASE_URL est requis pour provisionner les rôles")
    engine = create_async_engine(settings.BOOTSTRAP_DATABASE_URL, pool_pre_ping=True, echo=False)
    try:
        async with engine.begin() as connection:
            for statement in ROLE_STATEMENTS:
                await connection.execute(text(statement))
            await _set_app_password(connection, app_password)
    finally:
        await engine.dispose()
    print("Rôles PostgreSQL configurés sans afficher de secret.")


if __name__ == "__main__":
    asyncio.run(main())
