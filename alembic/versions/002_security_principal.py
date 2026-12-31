"""Ajoute les tables des principals, memberships et conversations.

Revision ID: 002_security_principal
Revises: 001_init_schema
"""

from collections.abc import Sequence

from alembic import op

revision: str = "002_security_principal"
down_revision: str | None = "001_init_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


UPGRADE_SQL = (
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'ragtime_login') THEN
            CREATE ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT PASSWORD NULL;
        END IF;
    END;
    $$;
    """,
    "ALTER ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;",
    "GRANT CONNECT ON DATABASE ragtime_db TO ragtime_login;",
    "GRANT USAGE ON SCHEMA public TO ragtime_login;",
    "GRANT ragtime_app TO ragtime_login;",
    """
    CREATE TABLE IF NOT EXISTS app_users (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        username VARCHAR(255) NOT NULL UNIQUE,
        hashed_password VARCHAR(255) NOT NULL,
        role VARCHAR(32) NOT NULL,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS tenant_memberships (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
        tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_membership_user_tenant UNIQUE (user_id, tenant_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS conversations (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        owner_user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    );
    """,
    # Le login applicatif ne conserve que les tables d'administration exigées
    # par l'autorisation applicative ; il ne lit pas les données tenant directement.
    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ragtime_login;",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON app_users, tenant_memberships, conversations, tenants TO ragtime_login;",
    # Ces tables sont lues avant SET ROLE avec autorisation applicative explicite.
    # Aucun grant direct au rôle tenant ragtime_app, y compris après les GRANT globaux.
    "REVOKE ALL ON app_users FROM ragtime_app;",
    "REVOKE ALL ON tenant_memberships FROM ragtime_app;",
    "REVOKE ALL ON conversations FROM ragtime_app;",
)


def upgrade() -> None:
    for statement in UPGRADE_SQL:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS conversations CASCADE;")
    op.execute("DROP TABLE IF EXISTS tenant_memberships CASCADE;")
    op.execute("DROP TABLE IF EXISTS app_users CASCADE;")
