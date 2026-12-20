"""Reproducible synthetic PostgreSQL patient-search benchmark for Phase 1.

Uses the documented baseline of 500 OPD patients/day across ten years
(1,825,000 synthetic rows), benchmarks the production repository search SQL on
the migrated schema, and removes every generated row in a finally block. No
real patient data is used or retained.

The benchmark runs in a dedicated performance database (default
``ehospital_perf``) so destructive fixture resets can never touch the shared
test database. The database is created and migrated to head automatically on
first run. Secondary patient indexes are dropped only for the bulk fixture load
and rebuilt from the migrated definitions, then ANALYZE runs before timings.
Cleanup truncates the synthetic tables (instant) and rebuilds indexes on the
empty tables, so even an interrupted run is recoverable by rerunning the script.
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

ROWS = 500 * 365 * 10
PREFIX = "PERF-PHASE1-"
MRN_PREFIX = "PERF-2026-"
FATHER_PREFIX = "PERF-FATHER-"
ALIAS_PREFIX = "PERF-ALIAS-"
PERF_DB_SUFFIX = "_perf"
REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / "apps" / "api" / "alembic.ini"

PATIENT_COLUMNS = (
    "patient_id, hospital_id, branch_id, mrn, status, full_name, father_name, "
    "date_of_birth, estimated_age, gender, mobile_last4, cnic_last4, city, address, "
    "is_temporary, temporary_notes, guardian_name, guardian_cnic_last4, guardian_relation, "
    "version, deceased_at, deceased_source"
)

# Mirrors PgPatientRepository.search() in
# apps/api/src/ehospital/modules/patient/infrastructure/patient_repository.py.
SEARCH_SQL = f"""
SELECT {PATIENT_COLUMNS} FROM ehospital.patients p
WHERE p.hospital_id = %(hospital_id)s
  AND (%(branch_id)s::uuid IS NULL OR p.branch_id = %(branch_id)s::uuid)
  AND (p.full_name ILIKE %(pattern)s OR p.mrn ILIKE %(pattern)s
       OR p.father_name ILIKE %(pattern)s OR p.mobile_last4 = %(digits)s)
UNION
SELECT {PATIENT_COLUMNS} FROM ehospital.patients p
WHERE p.hospital_id = %(hospital_id)s
  AND (%(branch_id)s::uuid IS NULL OR p.branch_id = %(branch_id)s::uuid)
  AND EXISTS (
    SELECT 1 FROM ehospital.patient_identifiers i
    WHERE i.patient_id = p.patient_id AND i.mrn ILIKE %(pattern)s
  )
ORDER BY full_name, patient_id
LIMIT 50 OFFSET 0
"""

# Statement timeout is only applied around measurements; bulk index builds and
# fixture cleanup run without it so slow GIN builds cannot be cancelled.
MEASURE_STATEMENT_TIMEOUT_MS = 30_000

DROP_PATIENT_INDEXES = (
    "DROP INDEX IF EXISTS ehospital.ix_patients_hospital_status",
    "DROP INDEX IF EXISTS ehospital.ix_patients_cnic_hash",
    "DROP INDEX IF EXISTS ehospital.ix_patients_full_name",
    "DROP INDEX IF EXISTS ehospital.ix_patients_mobile_last4",
    "DROP INDEX IF EXISTS ehospital.ix_patients_full_name_trgm",
    "DROP INDEX IF EXISTS ehospital.ix_patients_mrn_trgm",
    "DROP INDEX IF EXISTS ehospital.ix_patients_father_name_trgm",
    (
        "ALTER TABLE ehospital.patients "
        "DROP CONSTRAINT IF EXISTS patients_hospital_id_mrn_key"
    ),
)

RESTORE_PATIENT_INDEXES = (
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_hospital_status "
        "ON ehospital.patients (hospital_id, status)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_cnic_hash "
        "ON ehospital.patients (hospital_id, cnic_search_hash)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_full_name "
        "ON ehospital.patients (hospital_id, full_name)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_mobile_last4 "
        "ON ehospital.patients (hospital_id, mobile_last4)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_full_name_trgm "
        "ON ehospital.patients USING gin (full_name gin_trgm_ops)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_mrn_trgm "
        "ON ehospital.patients USING gin (mrn gin_trgm_ops)"
    ),
    (
        "CREATE INDEX IF NOT EXISTS ix_patients_father_name_trgm "
        "ON ehospital.patients USING gin (father_name gin_trgm_ops)"
    ),
)


def source_database_url() -> str:
    value = os.environ.get("DATABASE_URL") or os.environ.get("EHOSPITAL_DATABASE_URL")
    if not value:
        raise SystemExit("Set DATABASE_URL or EHOSPITAL_DATABASE_URL to PostgreSQL.")
    return value


def swap_database(url: str, database: str) -> str:
    parts = urlsplit(url.replace("+psycopg", ""))
    return urlunsplit(parts._replace(path="/" + database))


def perf_database_url() -> str:
    override = os.environ.get("PERF_DATABASE_URL")
    if override:
        url = override
    else:
        url = swap_database(source_database_url(), "ehospital" + PERF_DB_SUFFIX)
    database = urlsplit(url.replace("+psycopg", "")).path.lstrip("/")
    if PERF_DB_SUFFIX.strip("_") not in database:
        raise SystemExit(
            "The benchmark truncates synthetic fixture tables and therefore only "
            f"runs against a dedicated performance database whose name contains "
            f"'perf' (got {database!r}). Set PERF_DATABASE_URL accordingly."
        )
    return url


def ensure_database(perf_url: str) -> str:
    """Create the dedicated performance database if it does not exist yet."""
    database = urlsplit(perf_url.replace("+psycopg", "")).path.lstrip("/")
    admin_url = swap_database(perf_url, "postgres")
    with (
        psycopg.connect(admin_url, connect_timeout=10, autocommit=True) as conn,
        conn.cursor() as cur,
    ):
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
        if cur.fetchone() is None:
            cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            print(
                f"database: created dedicated benchmark database {database!r}",
                flush=True,
            )
        else:
            print(
                f"database: reusing dedicated benchmark database {database!r}",
                flush=True,
            )
    return database


def migrate_database(perf_url: str) -> None:
    alembic = shutil.which("alembic")
    if alembic is None:
        raise SystemExit(
            "Run this script through `uv run --project apps/api python ...`."
        )
    env = os.environ.copy()
    env["EHOSPITAL_DATABASE_URL"] = perf_url
    subprocess.run(
        [alembic, "-c", str(ALEMBIC_INI), "upgrade", "head"],
        check=True,
        cwd=str(REPO_ROOT),
        env=env,
    )


def ensure_fixture(cur: psycopg.Cursor[Any]) -> tuple[Any, Any]:
    cur.execute(
        """
        INSERT INTO ehospital.hospitals (code, name, timezone, currency_code)
        VALUES ('PERF-HOSP', 'Synthetic Performance Hospital', 'Asia/Karachi', 'PKR')
        ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name
        RETURNING hospital_id
        """
    )
    hospital_id = cur.fetchone()[0]
    cur.execute(
        """
        INSERT INTO ehospital.branches (hospital_id, code, name)
        VALUES (%s, 'PERF-BR', 'Synthetic Performance Branch')
        ON CONFLICT (hospital_id, code) DO UPDATE SET name = EXCLUDED.name
        RETURNING branch_id
        """,
        (hospital_id,),
    )
    branch_id = cur.fetchone()[0]
    return hospital_id, branch_id


def drop_patient_indexes(cur: psycopg.Cursor[Any]) -> None:
    for statement in DROP_PATIENT_INDEXES:
        cur.execute(statement)


def restore_patient_indexes(cur: psycopg.Cursor[Any]) -> None:
    cur.execute(
        "SELECT 1 FROM pg_constraint "
        "WHERE conname = 'patients_hospital_id_mrn_key' "
        "AND conrelid = 'ehospital.patients'::regclass"
    )
    if cur.fetchone() is None:
        cur.execute(
            "ALTER TABLE ehospital.patients ADD CONSTRAINT "
            "patients_hospital_id_mrn_key UNIQUE (hospital_id, mrn)"
        )
    for statement in RESTORE_PATIENT_INDEXES:
        cur.execute(statement)


def reset_benchmark_tables(cur: psycopg.Cursor[Any]) -> None:
    """Truncate synthetic fixture tables in the dedicated performance database."""
    cur.execute("TRUNCATE ehospital.patient_identifiers, ehospital.patients CASCADE")


def percentile(samples: list[float], fraction: float) -> float:
    ordered = sorted(samples)
    index = math.ceil(len(ordered) * fraction) - 1
    return ordered[max(0, min(len(ordered) - 1, index))]


def insert_synthetic_rows(
    cur: psycopg.Cursor[Any], hospital_id: Any, branch_id: Any, rows: int
) -> None:
    cur.execute(
        """
        INSERT INTO ehospital.patients
          (hospital_id, branch_id, mrn, full_name, father_name, gender, status,
           date_of_birth, mobile_last4, city)
        SELECT %(hospital)s, %(branch)s,
               %(mrn_prefix)s || lpad(g::text, 10, '0'),
               %(name_prefix)s || lpad(g::text, 10, '0'),
               %(father_prefix)s || lpad(mod(g, 10000)::text, 4, '0'),
               'U', 'ACTIVE', DATE '1980-01-01',
               lpad(mod(g, 10000)::text, 4, '0'), 'Synthetic'
        FROM generate_series(1, %(rows)s) AS g
        """,
        {
            "hospital": hospital_id,
            "branch": branch_id,
            "mrn_prefix": MRN_PREFIX,
            "name_prefix": PREFIX,
            "father_prefix": FATHER_PREFIX,
            "rows": rows,
        },
    )
    cur.execute(
        """
        INSERT INTO ehospital.patient_identifiers (patient_id, mrn, reason)
        SELECT patient_id, %(alias_prefix)s || lpad(rn::text, 10, '0'),
               'Synthetic benchmark alias'
        FROM (
          SELECT patient_id, row_number() OVER (ORDER BY mrn) AS rn
          FROM ehospital.patients
          WHERE mrn LIKE %(mrn_like)s
          ORDER BY mrn
          LIMIT 100
        ) AS aliases
        """,
        {"alias_prefix": ALIAS_PREFIX, "mrn_like": MRN_PREFIX + "%"},
    )


def query_cases() -> list[tuple[str, str, str, Any]]:
    # (label, search term, expected kind, validator)
    return [
        (
            "full-name exact fragment",
            PREFIX + "0000001234",
            "one row",
            lambda rows: len(rows) == 1 and rows[0][5] == PREFIX + "0000001234",
        ),
        (
            "10-digit MRN/name fragment",
            "0000001234",
            "one row",
            lambda rows: len(rows) == 1 and rows[0][3] == MRN_PREFIX + "0000001234",
        ),
        (
            "father-name fragment",
            "FATHER-4242",
            "50 rows",
            lambda rows: (
                len(rows) == 50 and all("FATHER-4242" in str(row[6]) for row in rows)
            ),
        ),
        (
            "4-digit broad fragment",
            "1234",
            "50 rows",
            lambda rows: len(rows) == 50,
        ),
        (
            "alias-only match",
            ALIAS_PREFIX + "0000000042",
            "one row",
            lambda rows: len(rows) == 1 and rows[0][3] == MRN_PREFIX + "0000000042",
        ),
        (
            "no-match hostile input",
            "NO-SUCH-PATIENT-ZZZZ",
            "zero rows",
            lambda rows: len(rows) == 0,
        ),
    ]


def configure_session(cur: psycopg.Cursor[Any], *, bulk: bool) -> None:
    cur.execute("SET statement_timeout = 0")
    if bulk:
        # Speed up the reproducible fixture build without changing query results.
        cur.execute("SET maintenance_work_mem = '1GB'")
        cur.execute("SET max_parallel_maintenance_workers = 4")
        cur.execute("SET work_mem = '64MB'")
        cur.execute("SET synchronous_commit = off")
    else:
        cur.execute("SET synchronous_commit = on")
        cur.execute(f"SET statement_timeout = {MEASURE_STATEMENT_TIMEOUT_MS}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=ROWS)
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    if args.rows < 1 or args.runs < 5:
        raise SystemExit("rows must be positive and runs must be at least 5")

    report_path = REPO_ROOT / "docs" / "qa" / "phase-1-patient-search-performance.md"
    started_all = time.perf_counter()
    perf_url = perf_database_url()
    database = ensure_database(perf_url)
    print("migrate: upgrading benchmark database to head", flush=True)
    migrate_database(perf_url)

    with psycopg.connect(perf_url.replace("+psycopg", ""), connect_timeout=10) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            configure_session(cur, bulk=True)
            hospital_id, branch_id = ensure_fixture(cur)
            try:
                print("cleanup: truncating any previous synthetic rows", flush=True)
                reset_benchmark_tables(cur)
                drop_patient_indexes(cur)

                print(
                    f"load: inserting {args.rows:,} synthetic patients with secondary "
                    "indexes dropped",
                    flush=True,
                )
                load_started = time.perf_counter()
                insert_synthetic_rows(cur, hospital_id, branch_id, args.rows)
                print(
                    f"load: inserted in {time.perf_counter() - load_started:.1f}s",
                    flush=True,
                )

                print("indexes: rebuilding migrated patient indexes", flush=True)
                build_started = time.perf_counter()
                restore_patient_indexes(cur)
                cur.execute("ANALYZE ehospital.patients")
                cur.execute("ANALYZE ehospital.patient_identifiers")
                build_seconds = time.perf_counter() - build_started
                print(
                    f"indexes: rebuilt and analyzed in {build_seconds:.1f}s", flush=True
                )

                configure_session(cur, bulk=False)
                cur.execute("SELECT version()")
                pg_version = str(cur.fetchone()[0])
                cur.execute(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE schemaname = 'ehospital' "
                    "AND tablename IN ('patients', 'patient_identifiers') "
                    "ORDER BY tablename, indexname"
                )
                index_rows = cur.fetchall()

                measurements: list[dict[str, Any]] = []
                for label, query, expectation, validator in query_cases():
                    params = {
                        "hospital_id": hospital_id,
                        "branch_id": branch_id,
                        "pattern": f"%{query}%",
                        "digits": query,
                    }
                    cur.execute(SEARCH_SQL, params)
                    warm_rows = cur.fetchall()
                    if not validator(warm_rows):
                        raise RuntimeError(
                            f"Correctness check failed for {label!r}: "
                            f"{len(warm_rows)} rows returned, expected {expectation}."
                        )
                    samples: list[float] = []
                    for _ in range(args.runs):
                        started = time.perf_counter()
                        cur.execute(SEARCH_SQL, params)
                        rows = cur.fetchall()
                        samples.append((time.perf_counter() - started) * 1000)
                        if not validator(rows):
                            raise RuntimeError(
                                f"Correctness check failed for {label!r} during "
                                f"measurement: {len(rows)} rows returned."
                            )
                    cur.execute(
                        "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + SEARCH_SQL, params
                    )
                    plan = "\n".join(str(row[0]) for row in cur.fetchall())
                    measurement = {
                        "label": label,
                        "query": query,
                        "rows": len(warm_rows),
                        "p50_ms": statistics.median(samples),
                        "p95_ms": percentile(samples, 0.95),
                        "max_ms": max(samples),
                        "plan": plan,
                    }
                    measurements.append(measurement)
                    print(
                        f"case={label!r} rows={len(warm_rows)} "
                        f"p50_ms={measurement['p50_ms']:.2f} "
                        f"p95_ms={measurement['p95_ms']:.2f} "
                        f"max_ms={measurement['max_ms']:.2f}",
                        flush=True,
                    )

                worst_p95 = max(float(item["p95_ms"]) for item in measurements)
                worst = max(measurements, key=lambda item: float(item["p95_ms"]))
                verdict = "PASS" if worst_p95 <= 2000.0 else "FAIL"
                measured_at = datetime.now(UTC).isoformat(timespec="seconds")
                table = "\n".join(
                    f"| `{item['query']}` — {item['label']} | {item['rows']} | "
                    f"{item['p50_ms']:.2f} | {item['p95_ms']:.2f} | "
                    f"{item['max_ms']:.2f} |"
                    for item in measurements
                )
                indexes = "\n".join(
                    f"- `{name}`: `{definition}`" for name, definition in index_rows
                )
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(
                    "# Phase 1 Patient Search Performance Evidence\n\n"
                    f"- Verdict: **{verdict}** — patient search p95 must be ≤ 2,000 ms.\n"
                    f"- Measured at: {measured_at}\n"
                    "- Dataset: **synthetic only**, generated and removed by "
                    "`scripts/performance/phase1_patient_search_benchmark.py`; "
                    "no real patient data is used or retained.\n"
                    f"- Scale: **{args.rows:,} synthetic patient rows** "
                    "(500 OPD patients/day × 365 days × 10 years) plus 100 synthetic "
                    "MRN-alias rows, on the migrated PostgreSQL schema.\n"
                    f"- Method: {args.runs} measured executions per query case after one "
                    "warm-up and `ANALYZE`; timings include query execution and result "
                    "fetching over the client connection. Secondary indexes were dropped "
                    "only for the bulk fixture load and rebuilt from the migrated "
                    f"definitions before measurement (rebuild+ANALYZE took {build_seconds:.1f}s).\n"
                    f"- Worst-case p95: **{worst_p95:.2f} ms** "
                    f"(case: `{worst['query']}` — {worst['label']}).\n"
                    "- Correctness checks: every warm-up and measured execution returned "
                    "the expected row shape/count (including an alias-only match and a "
                    "zero-row hostile input).\n"
                    "- Safety: the benchmark runs in the dedicated `"
                    f"{database}` database, creates its own synthetic hospital/branch "
                    "fixture, truncates only its synthetic fixture tables in cleanup, "
                    "and leaves the migrated schema/indexes in place.\n"
                    f"- Environment: PostgreSQL `{pg_version}`; database `{database}`; "
                    f"Python {platform.python_version()} on {platform.platform()}.\n\n"
                    "## Query timings (ms)\n\n"
                    "| Query case | Rows | p50 | p95 | max |\n"
                    "|---|---:|---:|---:|---:|\n"
                    f"{table}\n\n"
                    "## Index evidence\n\n"
                    f"{indexes}\n\n"
                    "Migration `0007_search_indexes.sql` adds the trigram GIN indexes "
                    "for wildcard name/MRN/father-name/alias predicates and the "
                    "`(hospital_id, mobile_last4)` btree index; the production search "
                    "query splits the alias branch with `UNION` so PostgreSQL can use "
                    "bitmap index scans instead of a full-table filter scan.\n\n"
                    f"## Query plan (worst case: `{worst['query']}` — {worst['label']})\n\n"
                    "```text\n"
                    f"{worst['plan']}\n"
                    "```\n",
                    encoding="utf-8",
                )
                elapsed = time.perf_counter() - started_all
                print(
                    f"rows={args.rows} runs={args.runs} worst_p95_ms={worst_p95:.2f} "
                    f"verdict={verdict} total_s={elapsed:.1f} report={report_path}",
                    flush=True,
                )
                if verdict != "PASS":
                    sys.exit(1)
            finally:
                print(
                    "cleanup: truncating synthetic benchmark rows and restoring indexes",
                    flush=True,
                )
                configure_session(cur, bulk=True)
                reset_benchmark_tables(cur)
                restore_patient_indexes(cur)
                cur.execute("ANALYZE ehospital.patients")
                cur.execute("ANALYZE ehospital.patient_identifiers")


if __name__ == "__main__":
    main()
