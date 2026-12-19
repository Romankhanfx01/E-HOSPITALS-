# ADR-004 — Authentication and session model

Status: **Accepted — human decision recorded 18 Dec 2026** (Phase 0). Owner: Solution Architect.
Raises: AGENTS.md §1 conflict rule; open-questions F-01.

## Context

SAD §8 states "OIDC/OAuth2 where supported; otherwise secure server-managed sessions".
SRS §3.4 and AUTH-005 require short-lived access JWTs with **rotating refresh tokens and
reuse detection**; AUTH-006 requires server-side session revocation and a user-visible
session list. EHP-STACK-001 §13 finding 1 already recommends following SRS.

## Options

1. Server-managed sessions only (SAD wording) — simpler revocation, but conflicts with a
   binding SRS design constraint and the AUTH-005 acceptance test.
2. Access JWT + rotating refresh stored hashed in PostgreSQL, with reuse detection,
   server-side revocation, 30-minute inactivity and 12-hour absolute limits (SRS).

## Decision

Option 2. The higher-ranked document wins: **SRS §3.4 / AUTH-005 / AUTH-006**.
SAD §8 is treated as superseded for R1; OIDC federation remains a V4 "Should" (SEC-001).

## Consequences

- Phase 1 adds session/refresh-token and `login_history` tables (absent from the starter SQL).
- Refresh tokens are hashed at rest, rotated on every use; reuse revokes the session family.
- Refresh cookie is HttpOnly/Secure/SameSite; CSRF protection on cookie-authenticated routes.
- BDD features `auth_login`, `mfa_totp`, `session_refresh_rotation` must prove the rules.
- SAD §8 should be corrected to match, with a note that enterprise federation is later.
