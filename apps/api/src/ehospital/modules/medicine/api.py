from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ehospital.modules.identity.contracts import CurrentUser, get_audit_writer, get_db
from ehospital.modules.organization.api.dependencies import require_permissions
from ehospital.modules.organization.application.errors import ConflictError, NotFoundError
from ehospital.shared.audit import AuditWriter
from ehospital.shared.errors import AppError

from .application import CreateMedicine, MedicineCatalogueService, UpdateMedicine
from .domain import Medicine
from .infrastructure import PgMedicineRepository

router = APIRouter(prefix="/api/v1/medicines", tags=["medicine catalogue"])


class MedicineRequest(BaseModel):
    code: str = Field(min_length=1, max_length=60)
    generic_name: str = Field(min_length=1, max_length=180)
    brand_name: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    active_ingredient: str = Field(min_length=1, max_length=180)
    unit: str = Field(default="UNIT", min_length=1, max_length=40)


class MedicineResponse(MedicineRequest):
    id: UUID
    hospital_id: UUID
    status: str
    version: int


class MedicineUpdateRequest(MedicineRequest):
    version: int = Field(ge=1)


def service(
    session: Session = Depends(get_db),  # noqa: B008
    audit: AuditWriter = Depends(get_audit_writer),  # noqa: B008
) -> MedicineCatalogueService:
    return MedicineCatalogueService(PgMedicineRepository(session), audit)


def out(m: Medicine) -> MedicineResponse:
    return MedicineResponse(
        id=m.id,
        hospital_id=m.hospital_id,
        code=m.code,
        generic_name=m.generic_name,
        brand_name=m.brand_name,
        strength=m.strength,
        dosage_form=m.dosage_form,
        active_ingredient=m.active_ingredient or "",
        unit=m.unit,
        status=m.status.value,
        version=m.version,
    )


def errors[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except ValueError as e:
        raise AppError("VALIDATION_ERROR", str(e), 422) from e
    except (NotFoundError, ConflictError) as e:
        raise AppError(
            "NOT_FOUND" if isinstance(e, NotFoundError) else "CONFLICT",
            str(e),
            404 if isinstance(e, NotFoundError) else 409,
        ) from e


@router.get("", response_model=list[MedicineResponse])
def list_medicines(
    current: CurrentUser = Depends(require_permissions("medicine:read")),  # noqa: B008
    svc: MedicineCatalogueService = Depends(service),  # noqa: B008
    branch_id: UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    status: str | None = None,
) -> list[MedicineResponse]:
    return [
        out(x) for x in svc.list(current.to_actor(), branch_id=branch_id, query=q, status=status)
    ]


@router.post("", response_model=MedicineResponse, status_code=201)
def create(
    payload: MedicineRequest,
    current: CurrentUser = Depends(require_permissions("medicine:manage")),  # noqa: B008
    svc: MedicineCatalogueService = Depends(service),  # noqa: B008
) -> MedicineResponse:
    return errors(
        lambda: out(svc.create(CreateMedicine(**payload.model_dump()), current.to_actor()))
    )


@router.patch("/{medicine_id}", response_model=MedicineResponse)
def update(
    medicine_id: UUID,
    payload: MedicineUpdateRequest,
    current: CurrentUser = Depends(require_permissions("medicine:manage")),  # noqa: B008
    svc: MedicineCatalogueService = Depends(service),  # noqa: B008
) -> MedicineResponse:
    return errors(
        lambda: out(
            svc.update(
                UpdateMedicine(
                    medicine_id=medicine_id,
                    **payload.model_dump(exclude={"code", "version"}),
                    expected_version=payload.version,
                ),
                current.to_actor(),
            )
        )
    )


@router.post("/{medicine_id}/deactivate", response_model=MedicineResponse)
def deactivate(
    medicine_id: UUID,
    current: CurrentUser = Depends(require_permissions("medicine:manage")),  # noqa: B008
    svc: MedicineCatalogueService = Depends(service),  # noqa: B008
) -> MedicineResponse:
    return errors(lambda: out(svc.deactivate(medicine_id, current.to_actor())))
