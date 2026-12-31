#!/bin/bash
# Provisionne le login applicatif après 01-init.sql, sans journaliser les secrets.
set -euo pipefail

: "${POSTGRES_USER:?POSTGRES_USER requis}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD requis}"
: "${POSTGRES_DB:?POSTGRES_DB requis}"
: "${RAGTIME_DB_PASSWORD:?RAGTIME_DB_PASSWORD requis}"

if [[ "$RAGTIME_DB_PASSWORD" == "$POSTGRES_PASSWORD" ]]; then
    echo "RAGTIME_DB_PASSWORD et POSTGRES_PASSWORD doivent être distincts" >&2
    exit 1
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v app_password="$RAGTIME_DB_PASSWORD" -v db_name="$POSTGRES_DB" <<'SQL'
SELECT format(
    'CREATE ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT PASSWORD %L',
    :'app_password'
)
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ragtime_login') \gexec

SELECT format(
    'ALTER ROLE ragtime_login WITH LOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT PASSWORD %L',
    :'app_password'
) \gexec

SELECT format('GRANT CONNECT ON DATABASE %I TO ragtime_login', :'db_name') \gexec
GRANT USAGE ON SCHEMA public TO ragtime_login;
GRANT ragtime_app TO ragtime_login;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ragtime_login;
GRANT SELECT, INSERT, UPDATE, DELETE ON app_users, tenant_memberships, conversations, tenants TO ragtime_login;

-- Les révocations suivent les GRANT globaux de 01-init.sql.
REVOKE ALL ON app_users FROM ragtime_app;
REVOKE ALL ON tenant_memberships FROM ragtime_app;
REVOKE ALL ON conversations FROM ragtime_app;
SQL
