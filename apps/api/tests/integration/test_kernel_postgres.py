"""Kernel integration tests — require a real PostgreSQL with migrations applied."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not set")
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        pytest.skip("PostgreSQL is unavailable in this environment")
    api_root = Path(__file__).resolve().parents[2]
    config = Config(str(api_root / "alembic.ini"))
    config.set_main_option("script_location", str(api_root / "migrations"))
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


def test_kernel_migrations_create_expected_tables(engine: Engine) -> None:
    with engine.connect() as connection:
        tables = set(
            connection.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema='ehospital'"
                )
            ).scalars()
        )
    assert {"outbox_events", "processed_events", "idempotency_keys", "audit_logs"} <= tables


def test_audit_logs_rejects_mutation(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO ehospital.audit_logs (action, entity_type) VALUES ('test', 'test')")
        )
        with pytest.raises(SQLAlchemyError):
            connection.execute(text("UPDATE ehospital.audit_logs SET action = 'changed'"))


def test_audit_hash_chain_links_consecutive_rows(engine: Engine) -> None:
    marker = uuid4().hex
    actions = (f"chain:{marker}:one", f"chain:{marker}:two")
    with engine.begin() as connection:
        for action in actions:
            connection.execute(
                text(
                    "INSERT INTO ehospital.audit_logs (action, entity_type) "
                    "VALUES (:action, 'test')"
                ),
                {"action": action},
            )
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT prev_hash, row_hash FROM ehospital.audit_logs "
                "WHERE action LIKE :action_prefix ORDER BY audit_id"
            ),
            {"action_prefix": f"chain:{marker}:%"},
        ).all()
        assert len(rows) == 2
        assert all(len(row[1]) == 64 for row in rows)
        assert rows[1][0] == rows[0][1]
        assert (
            connection.execute(text("SELECT ehospital.verify_audit_chain()")).scalar_one() is True
        )


def test_audit_logs_reject_truncate(engine: Engine) -> None:
    with engine.begin() as connection:
        with pytest.raises(SQLAlchemyError):
            connection.execute(text("TRUNCATE TABLE ehospital.audit_logs"))


def test_audit_chain_detects_offline_tampering(engine: Engine) -> None:
    """A super-user bypass using raw SQL is detectable by chain verification."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO ehospital.audit_logs (action, entity_type) "
                "VALUES ('tamper:test', 'test')"
            )
        )
    with engine.connect() as connection:
        assert (
            connection.execute(text("SELECT ehospital.verify_audit_chain()")).scalar_one() is True
        )
    with engine.connect() as connection:
        transaction = connection.begin()
        connection.execute(
            text("ALTER TABLE ehospital.audit_logs DISABLE TRIGGER audit_logs_no_mutation")
        )
        connection.execute(
            text("UPDATE ehospital.audit_logs SET reason = 'forged' WHERE action = 'tamper:test'")
        )
        assert (
            connection.execute(text("SELECT ehospital.verify_audit_chain()")).scalar_one() is False
        )
        transaction.rollback()
    with engine.connect() as connection:
        assert (
            connection.execute(text("SELECT ehospital.verify_audit_chain()")).scalar_one() is True
        )
