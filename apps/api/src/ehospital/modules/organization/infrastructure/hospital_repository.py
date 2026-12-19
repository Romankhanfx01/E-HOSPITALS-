"""PostgreSQL hospital repository."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import CursorResult, Row
from sqlalchemy.orm import Session

from ehospital.modules.organization.application.errors import ConflictError
from ehospital.modules.organization.domain.hospital import Hospital, HospitalSettings
from ehospital.modules.organization.domain.ports import HospitalRepository

_COLUMNS = (
    "hospital_id, code, name, legal_name, timezone, currency_code, status, address, phone, "
    "email, website, logo_url, registration_no, licence_no, settings, settings_version, "
    "created_at, updated_at"
)


def _json_obj(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, (str, bytes, bytearray)):
        loaded: object = json.loads(value)
        return dict(loaded) if isinstance(loaded, dict) else {}
    return {}


class PgHospitalRepository(HospitalRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: Row[Any]) -> Hospital:
        m = row._mapping
        raw_settings = _json_obj(m["settings"])
        settings = HospitalSettings.from_dict(raw_settings) if raw_settings else HospitalSettings()
        return Hospital(
            id=UUID(str(m["hospital_id"])),
            code=str(m["code"]),
            name=str(m["name"]),
            legal_name=m["legal_name"],
            timezone=str(m["timezone"]),
            currency_code=str(m["currency_code"]),
            status=str(m["status"]),
            address=m["address"],
            phone=m["phone"],
            email=m["email"],
            website=m["website"],
            logo_url=m["logo_url"],
            registration_no=m["registration_no"],
            licence_no=m["licence_no"],
            settings=settings,
            settings_version=int(m["settings_version"]),
            created_at=m["created_at"],
            updated_at=m["updated_at"],
        )

    def get(self, hospital_id: UUID) -> Hospital | None:
        row = self._session.execute(
            text(f"SELECT {_COLUMNS} FROM ehospital.hospitals WHERE hospital_id = :id"),  # nosec B608 - static column list; bound params
            {"id": hospital_id},
        ).first()
        return self._to_domain(row) if row else None

    def save_profile(self, hospital: Hospital) -> None:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    """UPDATE ehospital.hospitals SET
                     name = :name, legal_name = :legal_name, timezone = :timezone,
                     currency_code = :currency_code, address = :address, phone = :phone,
                     email = :email, website = :website, logo_url = :logo_url,
                     registration_no = :registration_no, licence_no = :licence_no,
                     updated_at = :updated_at
                   WHERE hospital_id = :id"""
                ),
                {
                    "id": hospital.id,
                    "name": hospital.name,
                    "legal_name": hospital.legal_name,
                    "timezone": hospital.timezone,
                    "currency_code": hospital.currency_code,
                    "address": hospital.address,
                    "phone": hospital.phone,
                    "email": hospital.email,
                    "website": hospital.website,
                    "logo_url": hospital.logo_url,
                    "registration_no": hospital.registration_no,
                    "licence_no": hospital.licence_no,
                    "updated_at": hospital.updated_at,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Hospital profile could not be saved")

    def save_settings(
        self,
        hospital: Hospital,
        *,
        changed_by: UUID,
        reason: str | None,
        expected_version: int,
    ) -> None:
        payload = json.dumps(hospital.settings.to_dict())
        result = cast(
            CursorResult[Any],
            self._session.execute(
                text(
                    """UPDATE ehospital.hospitals
                   SET settings = CAST(:settings AS jsonb),
                       settings_version = :new_version,
                       updated_at = :updated_at
                   WHERE hospital_id = :id AND settings_version = :expected_version"""
                ),
                {
                    "id": hospital.id,
                    "settings": payload,
                    "new_version": hospital.settings_version,
                    "updated_at": datetime.now(UTC),
                    "expected_version": expected_version,
                },
            ),
        )
        if result.rowcount != 1:
            raise ConflictError("Hospital settings were modified concurrently; retry")
        self._session.execute(
            text(
                """INSERT INTO ehospital.hospital_settings_history
                   (hospital_id, version, settings, changed_by, changed_at, reason)
                   VALUES (:hospital_id, :version, CAST(:settings AS jsonb), :changed_by,
                           :changed_at, :reason)"""
            ),
            {
                "hospital_id": hospital.id,
                "version": hospital.settings_version,
                "settings": payload,
                "changed_by": changed_by,
                "changed_at": datetime.now(UTC),
                "reason": reason,
            },
        )

    def list_settings_history(self, hospital_id: UUID) -> Sequence[dict[str, object]]:
        rows = self._session.execute(
            text(
                """SELECT version, settings, changed_by, changed_at, reason
                   FROM ehospital.hospital_settings_history
                   WHERE hospital_id = :id ORDER BY version DESC"""
            ),
            {"id": hospital_id},
        ).all()
        return [
            {
                "version": int(row._mapping["version"]),
                "settings": _json_obj(row._mapping["settings"]),
                "changed_by": str(row._mapping["changed_by"])
                if row._mapping["changed_by"]
                else None,
                "changed_at": row._mapping["changed_at"].isoformat()
                if row._mapping["changed_at"]
                else None,
                "reason": row._mapping["reason"],
            }
            for row in rows
        ]
