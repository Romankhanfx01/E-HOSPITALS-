"""Permission codes are resource:action and are checked server-side.
Reception Phase 2.2 permissions: reception:visit_manage, reception:queue_manage,
reception:queue_read. Order composer: order:create.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request

from ehospital.shared.errors import AppError


@dataclass(frozen=True)
class Permission:
    resource: str
    action: str

    @classmethod
    def parse(cls, value: str) -> Permission:
        parts = value.split(":")
        if len(parts) != 2 or not all(part.strip() for part in parts):
            raise ValueError(f"Invalid permission code: {value!r}")
        return cls(parts[0], parts[1])

    def __str__(self) -> str:
        return f"{self.resource}:{self.action}"


def require_permission(permission: str) -> Callable[[Request], None]:
    required = Permission.parse(permission)

    def dependency(request: Request) -> None:
        granted: set[str] = getattr(request.state, "permissions", set())
        if str(required) not in granted:
            raise AppError("FORBIDDEN", "Permission denied", status_code=403)

    return dependency
