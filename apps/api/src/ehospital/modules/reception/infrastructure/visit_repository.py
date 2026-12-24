from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.application.errors import ConflictError
from ehospital.modules.reception.domain.visit import Token, TokenStatus, Visit, VisitStatus
from ehospital.modules.reception.domain.visit_ports import TokenRepository, VisitRepository


class PgVisitRepository(VisitRepository):
    def __init__(self, session: Session) -> None:
        self.s = session

    def _to(self, r: Row[Any]) -> Visit:
        m = r._mapping
        return Visit(
            UUID(str(m["visit_id"])),
            m["visit_no"],
            UUID(str(m["hospital_id"])),
            UUID(str(m["branch_id"])),
            UUID(str(m["patient_id"])),
            UUID(str(m["department_id"])) if m["department_id"] else None,
            UUID(str(m["appointment_id"])) if m["appointment_id"] else None,
            m["visit_type"],
            VisitStatus(m["status"]),
            m["checked_in_at"],
            m["closed_at"],
            m["version"],
        )

    def add(self, v: Visit) -> None:
        self.s.execute(
            text(
                "INSERT INTO ehospital.patient_visits (visit_id,hospital_id,branch_id,patient_id,department_id,appointment_id,visit_no,visit_type,status,checked_in_at,version) VALUES (:id,:h,:b,:p,:d,:a,:n,:t,:s,:at,:v)"  # noqa: E501
            ),
            {
                "id": v.id,
                "h": v.hospital_id,
                "b": v.branch_id,
                "p": v.patient_id,
                "d": v.department_id,
                "a": v.appointment_id,
                "n": v.visit_no,
                "t": v.visit_type,
                "s": v.status.value,
                "at": v.checked_in_at,
                "v": v.version,
            },
        )

    def get(self, i: UUID) -> Visit | None:
        r = self.s.execute(
            text("SELECT * FROM ehospital.patient_visits WHERE visit_id=:id"), {"id": i}
        ).first()
        return self._to(r) if r else None

    def get_by_number(self, h: UUID, n: str) -> Visit | None:
        r = self.s.execute(
            text("SELECT * FROM ehospital.patient_visits WHERE hospital_id=:h AND visit_no=:n"),
            {"h": h, "n": n},
        ).first()
        return self._to(r) if r else None

    def get_by_appointment(self, h: UUID, appointment_id: UUID) -> Visit | None:
        r = self.s.execute(
            text(
                "SELECT * FROM ehospital.patient_visits "
                "WHERE hospital_id=:h AND appointment_id=:a LIMIT 1"
            ),
            {"h": h, "a": appointment_id},
        ).first()
        return self._to(r) if r else None

    def list_by_scope(self, h: UUID, b: UUID) -> Sequence[Visit]:
        return [
            self._to(r)
            for r in self.s.execute(
                text(
                    "SELECT * FROM ehospital.patient_visits WHERE hospital_id=:h AND branch_id=:b ORDER BY checked_in_at DESC"  # noqa: E501
                ),
                {"h": h, "b": b},
            ).all()
        ]

    def save(self, v: Visit, *, expected_version: int) -> None:
        r = cast(
            Any,
            self.s.execute(
                text(
                    "UPDATE ehospital.patient_visits SET status=:s,closed_at=:c,version=:v,updated_at=now() WHERE visit_id=:id AND hospital_id=:h AND branch_id=:b AND version=:e"  # noqa: E501
                ),
                {
                    "s": v.status.value,
                    "c": v.closed_at,
                    "v": v.version,
                    "id": v.id,
                    "h": v.hospital_id,
                    "b": v.branch_id,
                    "e": expected_version,
                },
            ),
        )
        if r.rowcount != 1:
            raise ConflictError("Visit was modified concurrently; retry")


class PgTokenRepository(TokenRepository):
    def __init__(self, session: Session) -> None:
        self.s = session

    def _to(self, r: Row[Any]) -> Token:
        m = r._mapping
        return Token(
            UUID(str(m["token_id"])),
            UUID(str(m["visit_id"])),
            UUID(str(m["hospital_id"])),
            UUID(str(m["branch_id"])),
            m["token_no"],
            UUID(str(m["department_id"])) if m["department_id"] else None,
            UUID(str(m["doctor_id"])) if m["doctor_id"] else None,
            m["priority"],
            TokenStatus(m["status"]),
            m["issued_at"],
            m["called_at"],
            m["completed_at"],
            m["version"],
        )

    def add(self, t: Token) -> None:
        self.s.execute(
            text(
                "INSERT INTO ehospital.opd_tokens (token_id,hospital_id,branch_id,visit_id,department_id,doctor_id,token_no,priority,status,issued_at,version) VALUES (:id,:h,:b,:v,:d,:doc,:n,:p,:s,:at,:ver)"  # noqa: E501
            ),
            {
                "id": t.id,
                "h": t.hospital_id,
                "b": t.branch_id,
                "v": t.visit_id,
                "d": t.department_id,
                "doc": t.doctor_id,
                "n": t.token_no,
                "p": t.priority,
                "s": t.status.value,
                "at": t.issued_at,
                "ver": t.version,
            },
        )

    def get(self, i: UUID) -> Token | None:
        r = self.s.execute(
            text("SELECT * FROM ehospital.opd_tokens WHERE token_id=:id"), {"id": i}
        ).first()
        return self._to(r) if r else None

    def list_by_scope(self, h: UUID, b: UUID) -> Sequence[Token]:
        return [
            self._to(r)
            for r in self.s.execute(
                text(
                    "SELECT * FROM ehospital.opd_tokens WHERE hospital_id=:h AND branch_id=:b ORDER BY issued_at,token_no"  # noqa: E501
                ),
                {"h": h, "b": b},
            ).all()
        ]

    def save(self, t: Token, *, expected_version: int) -> None:
        r = cast(
            Any,
            self.s.execute(
                text(
                    "UPDATE ehospital.opd_tokens SET status=:s,called_at=:c,completed_at=:done,version=:v,updated_at=now() WHERE token_id=:id AND hospital_id=:h AND branch_id=:b AND version=:e"  # noqa: E501
                ),
                {
                    "s": t.status.value,
                    "c": t.called_at,
                    "done": t.completed_at,
                    "v": t.version,
                    "id": t.id,
                    "h": t.hospital_id,
                    "b": t.branch_id,
                    "e": expected_version,
                },
            ),
        )
        if r.rowcount != 1:
            raise ConflictError("Token was modified concurrently; retry")
