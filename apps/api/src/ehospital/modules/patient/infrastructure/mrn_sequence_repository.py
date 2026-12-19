"""Atomic MRN counter. The caller's transaction holds the row lock until commit."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.modules.patient.domain.ports import MrnSequenceRepository


class PgMrnSequenceRepository(MrnSequenceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def next(self, hospital_id: UUID, year: int) -> int:
        params = {"hospital_id": hospital_id, "year": year}
        self._session.execute(
            text(
                """INSERT INTO ehospital.mrn_sequences (hospital_id, year, last_sequence)
                   VALUES (:hospital_id, :year, 0)
                   ON CONFLICT (hospital_id, year) DO NOTHING"""
            ),
            params,
        )
        row = self._session.execute(
            text(
                """SELECT last_sequence FROM ehospital.mrn_sequences
                   WHERE hospital_id = :hospital_id AND year = :year
                   FOR UPDATE"""
            ),
            params,
        ).one()
        next_value = int(row[0]) + 1
        self._session.execute(
            text(
                """UPDATE ehospital.mrn_sequences SET last_sequence = :next_value
                   WHERE hospital_id = :hospital_id AND year = :year"""
            ),
            {**params, "next_value": next_value},
        )
        return next_value
