"""Append-only audit writer. The database trigger forbids UPDATE/DELETE."""

from __future__ import annotations

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.shared.audit import AuditEvent


class PgAuditWriter:
    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, event: AuditEvent) -> None:
        self._session.execute(
            text(
                """INSERT INTO ehospital.audit_logs
                   (actor_user_id, action, entity_type, entity_id, reason, before_data,
                    after_data, correlation_id, hospital_id, branch_id)
                   VALUES (CAST(:actor AS uuid), :action, :entity_type, :entity_id, :reason,
                    CAST(:before AS jsonb), CAST(:after AS jsonb),
                    CAST(:correlation_id AS uuid), :hospital_id, :branch_id)"""
            ),
            {
                "actor": event.actor,
                "action": event.action,
                "entity_type": event.entity_type,
                "entity_id": event.entity_id,
                "reason": event.reason,
                "before": json.dumps(event.before) if event.before is not None else None,
                "after": json.dumps(event.after) if event.after is not None else None,
                "correlation_id": event.correlation_id,
                "hospital_id": event.hospital_id,
                "branch_id": event.branch_id,
            },
        )
