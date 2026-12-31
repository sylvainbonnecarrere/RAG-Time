"""Preuves d'intégration du login applicatif PostgreSQL non privilégié."""

import pytest
from app.core.config import settings
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_application_login_is_non_privileged_and_separated():
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    try:
        async with engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT current_user, rolsuper, rolbypassrls, rolinherit "
                        "FROM pg_roles WHERE rolname = current_user"
                    )
                )
            ).one()
            assert row[0] == "ragtime_login"
            assert row[1] is False
            assert row[2] is False
            assert row[3] is False

            # L'autorisation applicative permet la lecture des tables d'administration.
            await connection.execute(text("SELECT count(*) FROM app_users"))
            # Les données tenant ne sont pas accessibles directement par ce login.
            with pytest.raises(DBAPIError):
                await connection.execute(text("SELECT count(*) FROM documents"))
            await connection.rollback()

        async with engine.connect() as connection:
            try:
                await connection.execute(text("SET ROLE ragtime_app"))
                row = (
                    await connection.execute(
                        text("SELECT current_user, session_user")
                    )
                ).one()
                assert row[0] == "ragtime_app"
                assert row[1] == "ragtime_login"
                # Le rôle tenant ne peut pas lire les tables de principals.
                with pytest.raises(DBAPIError):
                    await connection.execute(text("SELECT count(*) FROM app_users"))
                await connection.rollback()
            finally:
                await connection.execute(text("RESET ROLE"))
                await connection.rollback()
    finally:
        await engine.dispose()
