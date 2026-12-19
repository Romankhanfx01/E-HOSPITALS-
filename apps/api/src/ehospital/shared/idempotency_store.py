"""PostgreSQL idempotency-key store with atomic reservation."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from ehospital.shared.idempotency import validate_key


class PgIdempotencyStore:
    def __init__(self, session: Session) -> None:
        self._session = session

    def try_reserve(self, key: str) -> bool:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    """INSERT INTO ehospital.idempotency_keys (idempotency_key, result_text)
                       VALUES (:key, '') ON CONFLICT (idempotency_key) DO NOTHING
                       RETURNING idempotency_key"""
                ),
                {"key": validate_key(key)},
            ),
        )
        return result.first() is not None

    def get(self, key: str) -> str | None:
        row = self._session.execute(
            text("SELECT result_text FROM ehospital.idempotency_keys WHERE idempotency_key = :key"),
            {"key": validate_key(key)},
        ).first()
        if row is None or not str(row[0]):
            return None
        return str(row[0])

    def put(self, key: str, result: str) -> None:
        self._session.execute(
            text(
                "UPDATE ehospital.idempotency_keys SET result_text = :result "
                "WHERE idempotency_key = :key"
            ),
            {"key": validate_key(key), "result": result},
        )
