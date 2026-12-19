# Organization module

Owns hospital profile and versioned settings, branches, departments, staff,
doctors (registration + expiry alerts) and the service catalogue with
effective-dated prices. Requirement IDs: ADM-001, ADM-002, ADM-003, ADM-004.

## Tables owned

`hospitals` (profile + `settings`/`settings_version`), `hospital_settings_history`,
`branches`, `departments`, `staff` (CNIC encrypted with pgcrypto + keyed HMAC
search hash), `doctors`, `doctor_leaves` (created for Phase 2.1), `service_catalog`,
`service_prices`.

## Permissions

| Permission | Use |
|---|---|
| `organization:read` | Read profile, settings, branches, departments, staff, doctors, services, prices |
| `organization:manage` | Update profile/settings, create/update/deactivate master data, add service prices |

## Endpoints (`/api/v1/organization`)

- `GET /hospital`, `PATCH /hospital/profile`
- `GET /hospital/settings`, `PUT /hospital/settings` (optimistic `expected_version`), `GET /hospital/settings/history`
- `GET|POST /branches`, `PATCH /branches/{id}`, `POST /branches/{id}/deactivate`
- `GET|POST /departments`, `PATCH /departments/{id}`, `POST /departments/{id}/deactivate`, `DELETE /departments/{id}`
- `GET|POST /staff`, `PATCH /staff/{id}`, `POST /staff/{id}/deactivate`
- `GET|POST /doctors`, `GET /doctors/credential-alerts`, `PATCH /doctors/{id}`, `POST /doctors/{id}/deactivate`
- `GET|POST /services`, `PATCH /services/{id}`, `POST /services/{id}/deactivate`, `DELETE /services/{id}`
- `GET|POST /services/{id}/prices`, `GET /services/{id}/price?branch_id=&payer_code=&on_date=`

## Rules

- Every mutation is audited with before/after values; `actor` is taken from the token.
- Tenant isolation: every repository read/write is filtered by the actor's `hospital_id`.
- Master data in use (departments referenced by staff/schedules/visits/tokens; services
  with prices or invoice lines) is rejected with 409 on delete — deactivate instead (ADM-004).
- Prices are half-open effective intervals `[effective_from, effective_to)`; adding a new
  price closes the current row at the new `effective_from`. Billing lines snapshot their
  unit price so issued invoices are never rewritten. Change reason is mandatory.
- Doctor credential status is `VALID` / `EXPIRING` (within alert window) / `EXPIRED`.
  Whether expiry blocks booking is policy **TBD-05**, decided before Phase 2.
- Doctor schedules and leave maintenance remain Phase 2.1; the `doctor_leaves` table is
  created here so the schema is forward-ready.

## Outbox events

None in this slice; organization changes are audit-only until downstream modules need them.
