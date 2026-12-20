# Phase 1 Patient Search Performance Evidence

- Verdict: **PASS** — patient search p95 must be ≤ 2,000 ms.
- Measured at: 2026-12-20T03:54:14+00:00
- Dataset: **synthetic only**, generated and removed by `scripts/performance/phase1_patient_search_benchmark.py`; no real patient data is used or retained.
- Scale: **1,825,000 synthetic patient rows** (500 OPD patients/day × 365 days × 10 years) plus 100 synthetic MRN-alias rows, on the migrated PostgreSQL schema.
- Method: 30 measured executions per query case after one warm-up and `ANALYZE`; timings include query execution and result fetching over the client connection. Secondary indexes were dropped only for the bulk fixture load and rebuilt from the migrated definitions before measurement (rebuild+ANALYZE took 35.0s).
- Worst-case p95: **327.09 ms** (case: `PERF-PHASE1-0000001234` — full-name exact fragment).
- Correctness checks: every warm-up and measured execution returned the expected row shape/count (including an alias-only match and a zero-row hostile input).
- Safety: the benchmark runs in the dedicated `ehospital_perf` database, creates its own synthetic hospital/branch fixture, truncates only its synthetic fixture tables in cleanup, and leaves the migrated schema/indexes in place.
- Environment: PostgreSQL `PostgreSQL 15.20 on x86_64-pc-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit`; database `ehospital_perf`; Python 3.14.0 on Windows-11-10.0.26200-SP0.

## Query timings (ms)

| Query case | Rows | p50 | p95 | max |
|---|---:|---:|---:|---:|
| `PERF-PHASE1-0000001234` — full-name exact fragment | 1 | 257.53 | 327.09 | 330.65 |
| `0000001234` — 10-digit MRN/name fragment | 1 | 64.50 | 92.45 | 98.37 |
| `FATHER-4242` — father-name fragment | 50 | 88.63 | 122.54 | 138.96 |
| `1234` — 4-digit broad fragment | 50 | 8.44 | 12.36 | 14.24 |
| `PERF-ALIAS-0000000042` — alias-only match | 1 | 4.42 | 5.48 | 5.86 |
| `NO-SUCH-PATIENT-ZZZZ` — no-match hostile input | 0 | 2.39 | 2.79 | 3.25 |

## Index evidence

- `ix_patient_identifiers_mrn_trgm`: `CREATE INDEX ix_patient_identifiers_mrn_trgm ON ehospital.patient_identifiers USING gin (mrn gin_trgm_ops)`
- `patient_identifiers_mrn_key`: `CREATE UNIQUE INDEX patient_identifiers_mrn_key ON ehospital.patient_identifiers USING btree (mrn)`
- `patient_identifiers_pkey`: `CREATE UNIQUE INDEX patient_identifiers_pkey ON ehospital.patient_identifiers USING btree (identifier_id)`
- `ix_patients_cnic_hash`: `CREATE INDEX ix_patients_cnic_hash ON ehospital.patients USING btree (hospital_id, cnic_search_hash)`
- `ix_patients_father_name_trgm`: `CREATE INDEX ix_patients_father_name_trgm ON ehospital.patients USING gin (father_name gin_trgm_ops)`
- `ix_patients_full_name`: `CREATE INDEX ix_patients_full_name ON ehospital.patients USING btree (hospital_id, full_name)`
- `ix_patients_full_name_trgm`: `CREATE INDEX ix_patients_full_name_trgm ON ehospital.patients USING gin (full_name gin_trgm_ops)`
- `ix_patients_hospital_status`: `CREATE INDEX ix_patients_hospital_status ON ehospital.patients USING btree (hospital_id, status)`
- `ix_patients_mobile_last4`: `CREATE INDEX ix_patients_mobile_last4 ON ehospital.patients USING btree (hospital_id, mobile_last4)`
- `ix_patients_mrn_trgm`: `CREATE INDEX ix_patients_mrn_trgm ON ehospital.patients USING gin (mrn gin_trgm_ops)`
- `patients_hospital_id_mrn_key`: `CREATE UNIQUE INDEX patients_hospital_id_mrn_key ON ehospital.patients USING btree (hospital_id, mrn)`
- `patients_pkey`: `CREATE UNIQUE INDEX patients_pkey ON ehospital.patients USING btree (patient_id)`

Migration `0007_search_indexes.sql` adds the trigram GIN indexes for wildcard name/MRN/father-name/alias predicates and the `(hospital_id, mobile_last4)` btree index; the production search query splits the alias branch with `UNION` so PostgreSQL can use bitmap index scans instead of a full-table filter scan.

## Query plan (worst case: `PERF-PHASE1-0000001234` — full-name exact fragment)

```text
Limit  (cost=4150.06..4150.19 rows=50 width=2779) (actual time=229.233..229.239 rows=1 loops=1)
  Buffers: shared hit=6821
  ->  Sort  (cost=4150.06..4151.89 rows=730 width=2779) (actual time=229.232..229.237 rows=1 loops=1)
        Sort Key: p.full_name, p.patient_id
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=6821
        ->  HashAggregate  (cost=4118.51..4125.81 rows=730 width=2779) (actual time=229.218..229.224 rows=1 loops=1)
              Group Key: p.patient_id, p.hospital_id, p.branch_id, p.mrn, p.status, p.full_name, p.father_name, p.date_of_birth, p.estimated_age, p.gender, p.mobile_last4, p.cnic_last4, p.city, p.address, p.is_temporary, p.temporary_notes, p.guardian_name, p.guardian_cnic_last4, p.guardian_relation, p.version, p.deceased_at, p.deceased_source
              Batches: 1  Memory Usage: 73kB
              Buffers: shared hit=6821
              ->  Append  (cost=1415.08..4078.36 rows=730 width=2779) (actual time=226.855..229.211 rows=1 loops=1)
                    Buffers: shared hit=6821
                    ->  Bitmap Heap Scan on patients p  (cost=1415.08..4055.70 rows=729 width=1596) (actual time=226.854..229.135 rows=1 loops=1)
                          Recheck Cond: (((full_name)::text ~~* '%PERF-PHASE1-0000001234%'::text) OR ((mrn)::text ~~* '%PERF-PHASE1-0000001234%'::text) OR ((father_name)::text ~~* '%PERF-PHASE1-0000001234%'::text) OR ((hospital_id = 'c1e14175-1d29-479c-ba52-976fd670eae4'::uuid) AND ((mobile_last4)::text = 'PERF-PHASE1-0000001234'::text)))
                          Rows Removed by Index Recheck: 1169
                          Filter: ((hospital_id = 'c1e14175-1d29-479c-ba52-976fd670eae4'::uuid) AND (branch_id = 'c23f2510-b12b-4f81-98ce-194637267112'::uuid))
                          Heap Blocks: exact=64
                          Buffers: shared hit=6819
                          ->  BitmapOr  (cost=1415.08..1415.08 rows=729 width=0) (actual time=226.830..226.832 rows=0 loops=1)
                                Buffers: shared hit=6755
                                ->  Bitmap Index Scan on ix_patients_full_name_trgm  (cost=0.00..529.37 rows=182 width=0) (actual time=225.650..225.651 rows=1170 loops=1)
                                      Index Cond: ((full_name)::text ~~* '%PERF-PHASE1-0000001234%'::text)
                                      Buffers: shared hit=6643
                                ->  Bitmap Index Scan on ix_patients_mrn_trgm  (cost=0.00..517.37 rows=182 width=0) (actual time=0.637..0.637 rows=0 loops=1)
                                      Index Cond: ((mrn)::text ~~* '%PERF-PHASE1-0000001234%'::text)
                                      Buffers: shared hit=57
                                ->  Bitmap Index Scan on ix_patients_father_name_trgm  (cost=0.00..361.37 rows=182 width=0) (actual time=0.530..0.530 rows=0 loops=1)
                                      Index Cond: ((father_name)::text ~~* '%PERF-PHASE1-0000001234%'::text)
                                      Buffers: shared hit=52
                                ->  Bitmap Index Scan on ix_patients_mobile_last4  (cost=0.00..6.25 rows=182 width=0) (actual time=0.011..0.011 rows=0 loops=1)
                                      Index Cond: ((hospital_id = 'c1e14175-1d29-479c-ba52-976fd670eae4'::uuid) AND ((mobile_last4)::text = 'PERF-PHASE1-0000001234'::text))
                                      Buffers: shared hit=3
                    ->  Nested Loop  (cost=3.68..11.71 rows=1 width=1596) (actual time=0.072..0.073 rows=0 loops=1)
                          Buffers: shared hit=2
                          ->  HashAggregate  (cost=3.25..3.26 rows=1 width=16) (actual time=0.071..0.071 rows=0 loops=1)
                                Group Key: i.patient_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=2
                                ->  Seq Scan on patient_identifiers i  (cost=0.00..3.25 rows=1 width=16) (actual time=0.069..0.069 rows=0 loops=1)
                                      Filter: ((mrn)::text ~~* '%PERF-PHASE1-0000001234%'::text)
                                      Rows Removed by Filter: 100
                                      Buffers: shared hit=2
                          ->  Index Scan using patients_pkey on patients p_1  (cost=0.43..8.45 rows=1 width=1596) (never executed)
                                Index Cond: (patient_id = i.patient_id)
                                Filter: ((hospital_id = 'c1e14175-1d29-479c-ba52-976fd670eae4'::uuid) AND (branch_id = 'c23f2510-b12b-4f81-98ce-194637267112'::uuid))
Planning:
  Buffers: shared hit=12
Planning Time: 0.986 ms
Execution Time: 230.090 ms
```
