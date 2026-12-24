"""PostgreSQL repository and context provider for laboratory results (Phase 3.4)."""

from __future__ import annotations

from datetime import date
from typing import Any, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from ehospital.shared.errors import ConflictError

from .results_domain import LabResult, LabResultItem, ResultContext
from .results_ports import LabResultRepository

_ITEM_COLUMNS = (
    "result_item_id, lab_result_id, parameter_id, value_numeric, "
    "value_text, unit, abnormal_flag, comment, reference_range_id, "
    "reference_range_low, reference_range_high, critical_low, critical_high, "
    "reference_range_text, delta_flag, delta_previous_value, delta_previous_result_id"
)
_RESULT_COLUMNS = (
    "lab_result_id, lab_order_item_id, hospital_id, branch_id, "
    "version_no, status, entered_by, verified_by, entered_at, "
    "verified_at, version, amendment_reason, amended_from_result_id, "
    "ordering_doctor_id, published_at"
)


def _as_float(value: Any) -> float | None:
    return float(value) if value is not None else None


def _as_uuid(value: Any) -> UUID | None:
    return UUID(str(value)) if value is not None else None


class PgResultContextProvider:
    """Resolve age/sex-effective ranges, critical limits and delta checks from PostgreSQL."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _order_context(
        self, lab_order_item_id: UUID
    ) -> tuple[UUID | None, date | None, str | None, UUID | None]:
        row = self._session.execute(
            text(
                "SELECT lo.ordered_by, p.date_of_birth, p.gender, p.patient_id "
                "FROM ehospital.lab_order_items loi "
                "JOIN ehospital.lab_orders lo ON lo.lab_order_id = loi.lab_order_id "
                "JOIN ehospital.patient_visits pv ON pv.visit_id = lo.visit_id "
                "JOIN ehospital.patients p ON p.patient_id = pv.patient_id "
                "WHERE loi.lab_order_item_id = :oi"
            ),
            {"oi": str(lab_order_item_id)},
        ).fetchone()
        if row is None:
            return None, None, None, None
        m = row._mapping
        return (
            _as_uuid(m["ordered_by"]),
            m["date_of_birth"],
            m["gender"],
            _as_uuid(m["patient_id"]),
        )

    def ordering_doctor_id(self, lab_order_item_id: UUID) -> UUID | None:
        return self._order_context(lab_order_item_id)[0]

    def resolve(
        self, *, lab_order_item_id: UUID, items: list[LabResultItem]
    ) -> dict[UUID, ResultContext]:
        doctor_id, dob, sex, patient_id = self._order_context(lab_order_item_id)
        age_days: int | None = None
        if dob is not None:
            age_days = (date.today() - dob).days
        contexts: dict[UUID, ResultContext] = {}
        for item in items:
            range_row = self._session.execute(
                text(
                    "SELECT reference_range_id, low_value, high_value, critical_low, "
                    "critical_high, age_min_days, age_max_days, sex "
                    "FROM ehospital.reference_ranges "
                    "WHERE parameter_id = :pid "
                    "AND effective_from <= CURRENT_DATE "
                    "AND (effective_to IS NULL OR effective_to >= CURRENT_DATE) "
                    "AND (sex IS NULL OR sex = :sex) "
                    "ORDER BY (sex IS NOT NULL) DESC, (age_min_days IS NOT NULL) DESC, "
                    "effective_from DESC"
                ),
                {"pid": str(item.parameter_id), "sex": sex},
            ).fetchall()
            chosen: Row[Any] | None = None
            for candidate in range_row:
                cm = candidate._mapping
                amin = cm["age_min_days"]
                amax = cm["age_max_days"]
                if age_days is None and (amin is not None or amax is not None):
                    continue
                if age_days is not None:
                    if amin is not None and age_days < int(amin):
                        continue
                    if amax is not None and age_days > int(amax):
                        continue
                chosen = candidate
                break
            range_id = (
                _as_uuid(chosen._mapping["reference_range_id"]) if chosen is not None else None
            )
            low = _as_float(chosen._mapping["low_value"]) if chosen is not None else None
            high = _as_float(chosen._mapping["high_value"]) if chosen is not None else None
            crit_low = _as_float(chosen._mapping["critical_low"]) if chosen is not None else None
            crit_high = _as_float(chosen._mapping["critical_high"]) if chosen is not None else None

            delta_flag: str | None = None
            delta_previous_value: float | None = None
            delta_previous_result_id: UUID | None = None
            param_row = self._session.execute(
                text(
                    "SELECT delta_check_pct FROM ehospital.lab_parameters WHERE parameter_id = :pid"
                ),
                {"pid": str(item.parameter_id)},
            ).fetchone()
            delta_pct = _as_float(param_row[0]) if param_row is not None else None
            if delta_pct is not None and item.value_numeric is not None and patient_id is not None:
                prev = self._session.execute(
                    text(
                        "SELECT rli.value_numeric, rli.lab_result_id "
                        "FROM ehospital.lab_result_items rli "
                        "JOIN ehospital.lab_results lr ON lr.lab_result_id = rli.lab_result_id "
                        "JOIN ehospital.lab_order_items loi "
                        "ON loi.lab_order_item_id = lr.lab_order_item_id "
                        "JOIN ehospital.lab_orders lo ON lo.lab_order_id = loi.lab_order_id "
                        "JOIN ehospital.patient_visits pv ON pv.visit_id = lo.visit_id "
                        "WHERE pv.patient_id = :patient AND rli.parameter_id = :pid "
                        "AND lr.status IN ('VERIFIED', 'AMENDED') "
                        "AND rli.value_numeric IS NOT NULL "
                        "ORDER BY lr.verified_at DESC NULLS LAST, lr.entered_at DESC "
                        "LIMIT 1"
                    ),
                    {"patient": str(patient_id), "pid": str(item.parameter_id)},
                ).fetchone()
                if prev is not None:
                    prev_value = _as_float(prev[0])
                    if prev_value is not None and prev_value != 0:
                        change_pct = abs(item.value_numeric - prev_value) / abs(prev_value) * 100
                        if change_pct >= delta_pct:
                            delta_flag = "DELTA"
                            delta_previous_value = prev_value
                            delta_previous_result_id = _as_uuid(prev[1])
            contexts[item.result_item_id] = ResultContext(
                reference_range_id=range_id,
                reference_range_low=low,
                reference_range_high=high,
                critical_low=crit_low,
                critical_high=crit_high,
                delta_flag=delta_flag,
                delta_previous_value=delta_previous_value,
                delta_previous_result_id=delta_previous_result_id,
                ordering_doctor_id=doctor_id,
            )
        return contexts


class PgLabResultRepository(LabResultRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_item(row: Row[Any]) -> LabResultItem:
        m = row._mapping
        return LabResultItem(
            result_item_id=UUID(str(m["result_item_id"])),
            lab_result_id=UUID(str(m["lab_result_id"])),
            parameter_id=UUID(str(m["parameter_id"])),
            value_numeric=_as_float(m["value_numeric"]),
            value_text=m["value_text"],
            unit=m["unit"],
            abnormal_flag=m["abnormal_flag"],
            comment=m["comment"],
            reference_range_id=_as_uuid(m["reference_range_id"]),
            reference_range_low=_as_float(m["reference_range_low"]),
            reference_range_high=_as_float(m["reference_range_high"]),
            critical_low=_as_float(m["critical_low"]),
            critical_high=_as_float(m["critical_high"]),
            reference_range_text=m["reference_range_text"],
            delta_flag=m["delta_flag"],
            delta_previous_value=_as_float(m["delta_previous_value"]),
            delta_previous_result_id=_as_uuid(m["delta_previous_result_id"]),
        )

    @staticmethod
    def _to_result(row: Row[Any], items: list[LabResultItem]) -> LabResult:
        m = row._mapping
        return LabResult(
            lab_result_id=UUID(str(m["lab_result_id"])),
            lab_order_item_id=UUID(str(m["lab_order_item_id"])),
            hospital_id=UUID(str(m["hospital_id"])),
            branch_id=UUID(str(m["branch_id"])),
            version_no=int(m["version_no"]),
            status=str(m["status"]),
            entered_by=_as_uuid(m["entered_by"]),
            verified_by=_as_uuid(m["verified_by"]),
            entered_at=m["entered_at"],
            verified_at=m["verified_at"],
            version=int(m["version"]),
            items=items,
            amendment_reason=m["amendment_reason"],
            amended_from_result_id=_as_uuid(m["amended_from_result_id"]),
            ordering_doctor_id=_as_uuid(m["ordering_doctor_id"]),
            published_at=m["published_at"],
        )

    def _insert_items(self, result: LabResult) -> None:
        for it in result.items:
            self._session.execute(
                text(
                    "INSERT INTO ehospital.lab_result_items "  # nosec B608 - static column list; bound params
                    "(" + _ITEM_COLUMNS + ", version, created_at, updated_at) "
                    "VALUES (:rid, :lid, :pid, :vn, :vt, :u, :af, :c, :rrid, :rrl, :rrh, "
                    ":cl, :ch, :rrt, :df, :dpv, :dprid, :ver, now(), now())"
                ),
                {
                    "rid": str(it.result_item_id),
                    "lid": str(result.lab_result_id),
                    "pid": str(it.parameter_id),
                    "vn": it.value_numeric,
                    "vt": it.value_text,
                    "u": it.unit,
                    "af": it.abnormal_flag,
                    "c": it.comment,
                    "rrid": str(it.reference_range_id) if it.reference_range_id else None,
                    "rrl": it.reference_range_low,
                    "rrh": it.reference_range_high,
                    "cl": it.critical_low,
                    "ch": it.critical_high,
                    "rrt": it.reference_range_text,
                    "df": it.delta_flag,
                    "dpv": it.delta_previous_value,
                    "dprid": str(it.delta_previous_result_id)
                    if it.delta_previous_result_id
                    else None,
                    "ver": 1,
                },
            )

    def items_for(self, lab_result_id: UUID) -> list[LabResultItem]:
        """Public item lookup for report rendering across module services."""
        rows = self._session.execute(
            text(
                "SELECT "  # nosec B608 - static column list; bound params
                + _ITEM_COLUMNS
                + " FROM ehospital.lab_result_items WHERE lab_result_id = :lid"
            ),
            {"lid": str(lab_result_id)},
        ).fetchall()
        return [self._to_item(r) for r in rows]

    def _items_for(self, lab_result_id: UUID) -> list[LabResultItem]:
        return self.items_for(lab_result_id)

    def add(self, result: LabResult) -> None:
        self._session.execute(
            text(
                "INSERT INTO ehospital.lab_results "  # nosec B608 - static column list; bound params
                "(" + _RESULT_COLUMNS + ", updated_at) "
                "VALUES (:id, :oi, :h, :b, :vn, :s, :eb, :vb, :ea, :va, "
                ":ver, :ar, :afr, :od, :pa, now())"
            ),
            {
                "id": str(result.lab_result_id),
                "oi": str(result.lab_order_item_id),
                "h": str(result.hospital_id),
                "b": str(result.branch_id),
                "vn": result.version_no,
                "s": result.status,
                "eb": str(result.entered_by) if result.entered_by else None,
                "vb": str(result.verified_by) if result.verified_by else None,
                "ea": result.entered_at,
                "va": result.verified_at,
                "ver": result.version,
                "ar": result.amendment_reason,
                "afr": str(result.amended_from_result_id)
                if result.amended_from_result_id
                else None,
                "od": str(result.ordering_doctor_id) if result.ordering_doctor_id else None,
                "pa": result.published_at,
            },
        )
        self._insert_items(result)

    def get(self, result_id: UUID, *, hospital_id: UUID, branch_id: UUID) -> LabResult | None:
        row = self._session.execute(
            text(
                "SELECT " + _RESULT_COLUMNS + " FROM ehospital.lab_results "  # nosec B608 - static column list; bound params
                "WHERE lab_result_id = :id AND hospital_id = :h AND branch_id = :b"
            ),
            {"id": str(result_id), "h": str(hospital_id), "b": str(branch_id)},
        ).fetchone()
        if row is None:
            return None
        return self._to_result(row, self._items_for(result_id))

    def list_for_order_item(self, order_item_id: UUID) -> list[LabResult]:
        rows = self._session.execute(
            text(
                "SELECT " + _RESULT_COLUMNS + " FROM ehospital.lab_results "  # nosec B608 - static column list; bound params
                "WHERE lab_order_item_id = :oi ORDER BY version_no DESC, entered_at DESC"
            ),
            {"oi": str(order_item_id)},
        ).fetchall()
        return [
            self._to_result(row, self._items_for(UUID(str(row._mapping["lab_result_id"]))))
            for row in rows
        ]

    def update(self, result: LabResult, *, expected_version: int) -> LabResult:
        res = self._session.execute(
            text(
                "UPDATE ehospital.lab_results SET status = :s, entered_by = :eb, "
                "verified_by = :vb, verified_at = :va, ordering_doctor_id = :od, "
                "published_at = :pa, version = version + 1, updated_at = now() "
                "WHERE lab_result_id = :id AND version = :ver AND status IN ('DRAFT', 'ENTERED')"
            ),
            {
                "s": result.status,
                "eb": str(result.entered_by) if result.entered_by else None,
                "vb": str(result.verified_by) if result.verified_by else None,
                "va": result.verified_at,
                "od": str(result.ordering_doctor_id) if result.ordering_doctor_id else None,
                "pa": result.published_at,
                "id": str(result.lab_result_id),
                "ver": expected_version,
            },
        )
        if cast(Any, res).rowcount == 0:
            raise ConflictError("result was modified concurrently; retry")
        self._session.execute(
            text("DELETE FROM ehospital.lab_result_items WHERE lab_result_id = :lid"),
            {"lid": str(result.lab_result_id)},
        )
        self._insert_items(result)
        return result

    def amend(self, original: LabResult, amended: LabResult, *, expected_version: int) -> LabResult:
        """Insert a new amendment row; the original verified row is never modified."""
        res = self._session.execute(
            text(
                "SELECT 1 FROM ehospital.lab_results "
                "WHERE lab_result_id = :id AND version = :ver AND status IN ('VERIFIED', 'AMENDED')"
            ),
            {"id": str(original.lab_result_id), "ver": expected_version},
        ).fetchone()
        if res is None:
            raise ConflictError("result was modified concurrently; retry")
        self.add(amended)
        return amended

    def list_published(
        self, *, hospital_id: UUID, branch_id: UUID, lab_order_item_id: UUID | None = None
    ) -> list[LabResult]:
        sql = (
            "SELECT " + _RESULT_COLUMNS + " FROM ehospital.lab_results "  # nosec B608 - static column list; bound params
            "WHERE hospital_id = :h AND branch_id = :b "
            "AND status IN ('VERIFIED', 'AMENDED') AND published_at IS NOT NULL"
        )
        params: dict[str, Any] = {"h": str(hospital_id), "b": str(branch_id)}
        if lab_order_item_id is not None:
            sql += " AND lab_order_item_id = :oi"
            params["oi"] = str(lab_order_item_id)
        sql += " ORDER BY published_at DESC"
        rows = self._session.execute(text(sql), params).fetchall()
        return [
            self._to_result(row, self._items_for(UUID(str(row._mapping["lab_result_id"]))))
            for row in rows
        ]
