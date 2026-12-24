"""Real PostgreSQL checks for the Phase 2.1 schema migration."""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text


@pytest.mark.integration
def test_phase2_1_tables_and_constraints_exist():
    url = os.environ.get("DATABASE_URL") or os.environ.get("EHOSPITAL_DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is required for PostgreSQL integration tests")
    engine = create_engine(url)
    with engine.begin() as connection:
        tables = (
            connection.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'ehospital' AND table_name IN "
                    "('doctor_schedules', 'doctor_leaves', 'appointments')"
                )
            )
            .scalars()
            .all()
        )
        assert set(tables) == {"doctor_schedules", "doctor_leaves", "appointments"}
        constraints = (
            connection.execute(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'ehospital.appointments'::regclass"
                )
            )
            .scalars()
            .all()
        )
        assert "appointments_status_check" in constraints
        assert "appointments_cancel_reason_check" in constraints
        assert uuid4() is not None
    engine.dispose()
