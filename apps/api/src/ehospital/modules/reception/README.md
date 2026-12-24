# Reception module

Owns OPD schedules, appointments, visits, tokens, and queue lifecycle. Tables are `appointments`, `patient_visits`, and `opd_tokens` (with schedule/leave read contracts from Organization). Publishes audited appointment/visit/queue mutations and consumes Patient identity and Organization availability contracts. Permissions: `reception:appointment_manage` and visit/queue permissions. Requirements: Phase 2.1–2.2.
