"""Department domain entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4


@dataclass(slots=True)
class Department:
    """Department entity."""

    id: UUID
    hospital_id: UUID
    branch_id: UUID
    name: str
    code: str
    description: str | None = None
    is_active: bool = True
    parent_id: UUID | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        hospital_id: UUID,
        branch_id: UUID,
        name: str,
        code: str,
        description: str | None = None,
        parent_id: UUID | None = None,
    ) -> Department:
        """Factory method to create a new department."""
        return cls(
            id=uuid4(),
            hospital_id=hospital_id,
            branch_id=branch_id,
            name=name.strip(),
            code=code.strip().upper(),
            description=description.strip() if description else None,
            parent_id=parent_id,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Department):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
