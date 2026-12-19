"""PostgreSQL login-history repository (append-only)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.identity.domain.ports import LoginHistoryRepository


class PgLoginHistoryRepository(LoginHistoryRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def record_login(
        self,
        user_id: UUID | None,
        success: bool,
        ip_address: str | None,
        user_agent: str | None,
        mfa_used: bool,
        failure_reason: str | None = None,
    ) -> None:
        hospital_id = None
        if user_id is not None:
            row = self._session.execute(
                text("SELECT hospital_id FROM ehospital.users WHERE user_id = :id"),
                {"id": user_id},
            ).first()
            hospital_id = row._mapping["hospital_id"] if row else None
        self._session.execute(
            text(
                """INSERT INTO ehospital.login_history
                   (hospital_id, user_id, success, ip_address, user_agent, mfa_used,
                    failure_reason, occurred_at)
                   VALUES (:hospital_id, :user_id, :success,
                    CAST(:ip AS inet), :user_agent, :mfa_used, :reason, now())"""
            ),
            {
                "hospital_id": hospital_id,
                "user_id": user_id,
                "success": success,
                "ip": ip_address,
                "user_agent": user_agent,
                "mfa_used": mfa_used,
                "reason": failure_reason,
            },
        )

    def get_user_history(
        self, user_id: UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[dict[str, object]]:
        rows = self._session.execute(
            text(
                """SELECT login_id, user_id, success, ip_address, user_agent, mfa_used,
                          failure_reason, occurred_at
                   FROM ehospital.login_history WHERE user_id = :user_id
                   ORDER BY occurred_at DESC LIMIT :limit OFFSET :offset"""
            ),
            {"user_id": user_id, "limit": limit, "offset": offset},
        ).all()
        return [
            {
                "id": row._mapping["login_id"],
                "user_id": str(row._mapping["user_id"]),
                "success": bool(row._mapping["success"]),
                "ip_address": str(row._mapping["ip_address"])
                if row._mapping["ip_address"]
                else None,
                "user_agent": row._mapping["user_agent"],
                "mfa_used": bool(row._mapping["mfa_used"]),
                "failure_reason": row._mapping["failure_reason"],
                "occurred_at": row._mapping["occurred_at"],
            }
            for row in rows
        ]
