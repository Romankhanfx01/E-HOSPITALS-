"""OPD visit lifecycle and queue token state machines."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4


class VisitStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class TokenStatus(StrEnum):
    WAITING = "WAITING"
    CALLED = "CALLED"
    IN_CONSULTATION = "IN_CONSULTATION"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"


_ALLOWED: dict[TokenStatus, frozenset[TokenStatus]] = {
    TokenStatus.WAITING: frozenset(
        {TokenStatus.CALLED, TokenStatus.CANCELLED, TokenStatus.NO_SHOW}
    ),
    TokenStatus.CALLED: frozenset(
        {
            TokenStatus.WAITING,
            TokenStatus.IN_CONSULTATION,
            TokenStatus.CANCELLED,
            TokenStatus.NO_SHOW,
        }
    ),
    TokenStatus.IN_CONSULTATION: frozenset({TokenStatus.COMPLETED}),
    TokenStatus.COMPLETED: frozenset(),
    TokenStatus.CANCELLED: frozenset(),
    TokenStatus.NO_SHOW: frozenset(),
}


@dataclass(frozen=True, slots=True)
class Visit:
    id: UUID
    visit_no: str
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    department_id: UUID | None
    appointment_id: UUID | None
    visit_type: str
    status: VisitStatus = VisitStatus.OPEN
    checked_in_at: datetime | None = None
    closed_at: datetime | None = None
    version: int = 1

    @classmethod
    def check_in(
        cls,
        *,
        visit_no: str,
        hospital_id: UUID,
        branch_id: UUID,
        patient_id: UUID,
        visit_type: str,
        department_id: UUID | None,
        appointment_id: UUID | None,
        checked_in_at: datetime,
    ) -> Visit:
        if not visit_no.strip() or not visit_type.strip():
            raise ValueError("visit number and type are required")
        if checked_in_at.tzinfo is None:
            raise ValueError("checked_in_at must be timezone-aware")
        return cls(
            uuid4(),
            visit_no.strip(),
            hospital_id,
            branch_id,
            patient_id,
            department_id,
            appointment_id,
            visit_type.strip(),
            checked_in_at=checked_in_at,
        )

    def close(self, at: datetime) -> Visit:
        if self.status != VisitStatus.OPEN:
            raise ValueError("visit is not open")
        return self._replace(status=VisitStatus.CLOSED, closed_at=at, version=self.version + 1)

    def _replace(self, **changes: object) -> Visit:
        values = {field: getattr(self, field) for field in self.__dataclass_fields__}
        values.update(changes)
        return Visit(**values)


@dataclass(frozen=True, slots=True)
class Token:
    id: UUID
    visit_id: UUID
    hospital_id: UUID
    branch_id: UUID
    token_no: str
    department_id: UUID | None
    doctor_id: UUID | None
    priority: str = "NORMAL"
    status: TokenStatus = TokenStatus.WAITING
    issued_at: datetime | None = None
    called_at: datetime | None = None
    completed_at: datetime | None = None
    version: int = 1

    @classmethod
    def issue(
        cls,
        *,
        visit: Visit,
        token_no: str,
        priority: str,
        issued_at: datetime,
        department_id: UUID | None,
        doctor_id: UUID | None,
    ) -> Token:
        if visit.status != VisitStatus.OPEN:
            raise ValueError("token requires an open visit")
        if not token_no.strip():
            raise ValueError("token number is required")
        if issued_at.tzinfo is None:
            raise ValueError("issued_at must be timezone-aware")
        return cls(
            uuid4(),
            visit.id,
            visit.hospital_id,
            visit.branch_id,
            token_no.strip(),
            department_id,
            doctor_id,
            priority.strip() or "NORMAL",
            issued_at=issued_at,
        )

    def transition(self, target: TokenStatus, *, at: datetime) -> Token:
        if target not in _ALLOWED[self.status]:
            raise ValueError(f"invalid token transition: {self.status} -> {target}")
        if at.tzinfo is None:
            raise ValueError("transition time must be timezone-aware")
        return self._replace(
            status=target,
            called_at=at if target == TokenStatus.CALLED else self.called_at,
            completed_at=at if target == TokenStatus.COMPLETED else self.completed_at,
            version=self.version + 1,
        )

    def _replace(self, **changes: object) -> Token:
        values = {field: getattr(self, field) for field in self.__dataclass_fields__}
        values.update(changes)
        return Token(**values)
