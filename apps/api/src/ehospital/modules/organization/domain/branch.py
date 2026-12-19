"""Hospital branch / campus (ADM-001)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9-]{1,19}$")


class BranchStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


def normalize_code(value: str, field_name: str = "code") -> str:
    code = value.strip().upper()
    if not _CODE.fullmatch(code):
        raise ValueError(f"{field_name} must be 2-20 uppercase letters, digits or hyphens")
    return code


@dataclass(slots=True)
class Branch:
    id: UUID
    hospital_id: UUID
    code: str
    name: str
    address: str | None = None
    phone: str | None = None
    status: BranchStatus = BranchStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        *,
        hospital_id: UUID,
        code: str,
        name: str,
        address: str | None = None,
        phone: str | None = None,
    ) -> Branch:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 200:
            raise ValueError("Branch name is required and at most 200 characters")
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            code=normalize_code(code),
            name=clean_name,
            address=address.strip() if address and address.strip() else None,
            phone=phone.strip() if phone and phone.strip() else None,
        )

    def update(self, *, name: str, address: str | None, phone: str | None) -> None:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 200:
            raise ValueError("Branch name is required and at most 200 characters")
        self.name = clean_name
        self.address = address.strip() if address and address.strip() else None
        self.phone = phone.strip() if phone and phone.strip() else None
        self.updated_at = datetime.now(UTC)

    def deactivate(self) -> None:
        self.status = BranchStatus.INACTIVE
        self.updated_at = datetime.now(UTC)
