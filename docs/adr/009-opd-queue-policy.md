# ADR-009: OPD Queue Priority and State Policy

- **Status:** Accepted
- **Date:** 2026-12-19
- **Scope:** Phase 2 OPD / TBD-07

## Decision

OPD queue transitions are explicit and server-authoritative. The initial Phase 2 state model is `WAITING → CALLED → IN_CONSULTATION → COMPLETED`, with `CALLED → WAITING` for recall and permitted cancellation/no-show transitions. Queue priority is configurable and no priority category is assumed by the domain. Cancellation, no-show, recall, reassignment and priority changes require the applicable permission and produce audit history.

## Consequences

- The UI renders only transitions returned or permitted by the API.
- Invalid transitions are rejected consistently by domain and API layers.
- Priority policy can evolve without changing the core state machine.
