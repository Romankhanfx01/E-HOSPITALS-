"""Shared service helpers: permission check and audited mutations."""

from __future__ import annotations

from uuid import UUID, uuid4

from ehospital.modules.identity.contracts import ActingUser
from ehospital.modules.organization.application.errors import AuthorizationError
from ehospital.shared.audit import AuditEvent, AuditWriter


def correlation_uuid(actor: ActingUser) -> str:
    try:
        UUID(actor.correlation_id)
    except ValueError:
        return str(uuid4())
    return actor.correlation_id


class AuditedService:
    """Base class enforcing server-side permission checks and audit entries."""

    def __init__(self, audit_writer: AuditWriter | None = None) -> None:
        self.audit_writer = audit_writer

    def require(self, actor: ActingUser, permission: str) -> None:
        if not actor.can(permission):
            raise AuthorizationError(f"Missing permission: {permission}")

    def audit(
        self,
        actor: ActingUser,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        *,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
        reason: str | None = None,
    ) -> None:
        if self.audit_writer is None:
            return
        self.audit_writer.append(
            AuditEvent(
                actor=str(actor.user_id),
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before=before,
                after=after,
                reason=reason,
                correlation_id=correlation_uuid(actor),
                hospital_id=actor.hospital_id,
                branch_id=actor.branch_id,
            )
        )
