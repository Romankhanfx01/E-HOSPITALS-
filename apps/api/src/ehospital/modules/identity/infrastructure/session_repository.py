"""PostgreSQL session repository with refresh rotation and reuse detection."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import CursorResult, Row
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.ports import SessionRepository


class PgSessionRepository(SessionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def create_session(
        self,
        session_id: UUID,
        user_id: UUID,
        refresh_token_hash: str,
        user_agent: str | None,
        ip_address: str | None,
        expires_at: int,
    ) -> UUID:
        """Create a session. ``expires_at`` is the absolute session expiry (unix)."""
        user = self._session.execute(
            text("SELECT hospital_id FROM ehospital.users WHERE user_id = :id"),
            {"id": user_id},
        ).first()
        if not user:
            raise ValueError("User not found")

        self._session.execute(
            text(
                """INSERT INTO ehospital.sessions
                   (session_id, user_id, hospital_id, refresh_token_hash, user_agent,
                    ip_address, created_at, last_used_at, expires_at)
                   VALUES (:id, :user_id, :hospital_id, :hash, :user_agent,
                    CAST(:ip AS inet), now(), now(), to_timestamp(:expires_at))"""
            ),
            {
                "id": session_id,
                "user_id": user_id,
                "hospital_id": user._mapping["hospital_id"],
                "hash": refresh_token_hash,
                "user_agent": user_agent,
                "ip": ip_address,
                "expires_at": expires_at,
            },
        )
        return session_id

    def get_session(self, session_id: UUID) -> dict[str, object] | None:
        row = self._session.execute(
            text(
                "SELECT session_id, user_id, hospital_id, family_id, user_agent, "
                "ip_address, created_at, last_used_at, expires_at, revoked_at, revoked_reason "
                "FROM ehospital.sessions WHERE session_id = :id"
            ),
            {"id": session_id},
        ).first()
        return self._to_dict(row) if row else None

    def touch_session(self, session_id: UUID) -> None:
        self._session.execute(
            text(
                """UPDATE ehospital.sessions SET last_used_at = now()
                   WHERE session_id = :id AND revoked_at IS NULL"""
            ),
            {"id": session_id},
        )

    def get_user_sessions(
        self, user_id: UUID, idle_timeout_minutes: int = 30
    ) -> Sequence[dict[str, object]]:
        rows = self._session.execute(
            text(
                "SELECT session_id, user_id, hospital_id, family_id, user_agent, "
                "ip_address, created_at, last_used_at, expires_at, revoked_at, revoked_reason "
                "FROM ehospital.sessions "
                "WHERE user_id = :user_id AND revoked_at IS NULL "
                "AND expires_at > now() "
                "AND last_used_at > now() - make_interval(mins => :idle) "
                "ORDER BY created_at DESC"
            ),
            {"user_id": user_id, "idle": idle_timeout_minutes},
        ).all()
        return [self._to_dict(row) for row in rows]

    def revoke_session(self, session_id: UUID, reason: str = "logout") -> bool:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    """UPDATE ehospital.sessions SET revoked_at = now(), revoked_reason = :reason
                       WHERE session_id = :id AND revoked_at IS NULL"""
                ),
                {"id": session_id, "reason": reason},
            ),
        )
        return bool(result.rowcount == 1)

    def revoke_user_sessions(self, user_id: UUID, reason: str = "user_deactivated") -> int:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    """UPDATE ehospital.sessions
                       SET revoked_at = now(), revoked_reason = :reason
                       WHERE user_id = :user_id AND revoked_at IS NULL"""
                ),
                {"user_id": user_id, "reason": reason},
            ),
        )
        return int(result.rowcount or 0)

    def rotate_refresh_token(
        self,
        session_id: UUID,
        old_refresh_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: int,
        idle_timeout_minutes: int = 30,
    ) -> str:
        """Atomically rotate a refresh token.

        The conditional UPDATE is the single point of serialisation: a second
        concurrent presentation of the same token updates zero rows, then the
        follow-up SELECT sees a mismatching hash and revokes the family.
        """
        rotated = self._session.execute(
            text(
                """UPDATE ehospital.sessions
                   SET refresh_token_hash = :new_hash, last_used_at = now(),
                       expires_at = LEAST(to_timestamp(:expires_at), expires_at)
                   WHERE session_id = :id AND refresh_token_hash = :old_hash
                     AND revoked_at IS NULL AND expires_at > now()
                     AND last_used_at > now() - make_interval(mins => :idle)
                   RETURNING session_id"""
            ),
            {
                "id": session_id,
                "old_hash": old_refresh_token_hash,
                "new_hash": new_refresh_token_hash,
                "expires_at": new_expires_at,
                "idle": idle_timeout_minutes,
            },
        ).first()
        if rotated is not None:
            return "rotated"

        session = self._session.execute(
            text(
                "SELECT refresh_token_hash, family_id, revoked_at FROM ehospital.sessions "
                "WHERE session_id = :id FOR UPDATE"
            ),
            {"id": session_id},
        ).first()
        if session is None or session._mapping["revoked_at"] is not None:
            return "invalid"
        if str(session._mapping["refresh_token_hash"]) != old_refresh_token_hash:
            # Reuse detected: revoke the whole family (all sessions sharing family_id).
            self._session.execute(
                text(
                    """UPDATE ehospital.sessions
                       SET revoked_at = now(), revoked_reason = 'token_reuse'
                       WHERE family_id = :family_id AND revoked_at IS NULL"""
                ),
                {"family_id": session._mapping["family_id"]},
            )
            return "reused"
        return "invalid"

    def validate_refresh_token(
        self,
        session_id: UUID,
        refresh_token_hash: str,
        idle_timeout_minutes: int = 30,
    ) -> bool:
        row = self._session.execute(
            text(
                """SELECT 1 FROM ehospital.sessions
                   WHERE session_id = :id AND refresh_token_hash = :hash
                     AND revoked_at IS NULL AND expires_at > now()
                     AND last_used_at > now() - make_interval(mins => :idle)"""
            ),
            {"id": session_id, "hash": refresh_token_hash, "idle": idle_timeout_minutes},
        ).first()
        return row is not None

    @staticmethod
    def _to_dict(row: Row[Any]) -> dict[str, object]:
        m = row._mapping
        return {
            "id": m["session_id"],
            "user_id": str(m["user_id"]),
            "hospital_id": str(m["hospital_id"]),
            "family_id": m["family_id"],
            "user_agent": m["user_agent"],
            "ip_address": str(m["ip_address"]) if m["ip_address"] else None,
            "created_at": m["created_at"],
            "last_used_at": m["last_used_at"],
            "expires_at": m["expires_at"],
            "revoked_at": m["revoked_at"],
            "revoked_reason": m["revoked_reason"],
        }
