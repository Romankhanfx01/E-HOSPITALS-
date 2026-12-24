"""Repository port for the laboratory catalogue (Phase 3.1)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from uuid import UUID

from .domain import (
    LabCatalogueImport,
    LabParameter,
    LabProfile,
    LabTest,
    ReferenceRange,
)


class LabCatalogueRepository(ABC):
    @abstractmethod
    def department_exists(self, hospital_id: UUID, department_id: UUID) -> bool: ...

    @abstractmethod
    def department_head(self, hospital_id: UUID, department_id: UUID) -> UUID | None: ...

    @abstractmethod
    def service_exists(self, hospital_id: UUID, service_id: UUID) -> bool: ...

    @abstractmethod
    def get_test(self, lab_test_id: UUID) -> LabTest | None: ...

    @abstractmethod
    def get_test_by_code(self, hospital_id: UUID, code: str) -> LabTest | None: ...

    @abstractmethod
    def list_tests(
        self,
        hospital_id: UUID,
        *,
        query: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> list[LabTest]: ...

    @abstractmethod
    def add_test(self, test: LabTest) -> None: ...

    @abstractmethod
    def save_test(self, test: LabTest, *, expected_version: int) -> None: ...

    @abstractmethod
    def get_profile(self, lab_profile_id: UUID) -> LabProfile | None: ...

    @abstractmethod
    def get_profile_by_code(self, hospital_id: UUID, code: str) -> LabProfile | None: ...

    @abstractmethod
    def list_profiles(
        self,
        hospital_id: UUID,
        *,
        query: str | None = None,
        status: str | None = None,
    ) -> list[LabProfile]: ...

    @abstractmethod
    def add_profile(self, profile: LabProfile, test_ids: list[UUID]) -> None: ...

    @abstractmethod
    def save_profile(
        self, profile: LabProfile, *, expected_version: int, test_ids: list[UUID] | None = None
    ) -> None: ...

    @abstractmethod
    def get_parameter(self, parameter_id: UUID) -> LabParameter | None: ...

    @abstractmethod
    def get_parameter_by_code(self, lab_test_id: UUID, code: str) -> LabParameter | None: ...

    @abstractmethod
    def list_parameters(
        self, hospital_id: UUID, *, lab_test_id: UUID | None = None
    ) -> list[LabParameter]: ...

    @abstractmethod
    def add_parameter(self, parameter: LabParameter) -> None: ...

    @abstractmethod
    def update_parameter(self, parameter: LabParameter) -> None: ...

    @abstractmethod
    def list_ranges(self, parameter_id: UUID) -> list[ReferenceRange]: ...

    @abstractmethod
    def close_active_range(
        self,
        parameter_id: UUID,
        *,
        effective_to: date,
        age_min_days: int | None,
        age_max_days: int | None,
        sex: str | None,
    ) -> None: ...

    @abstractmethod
    def add_reference_range(self, reference_range: ReferenceRange) -> None: ...

    @abstractmethod
    def stage_import(self, import_record: LabCatalogueImport) -> None: ...

    @abstractmethod
    def get_import(self, import_id: UUID, hospital_id: UUID) -> LabCatalogueImport | None: ...

    @abstractmethod
    def list_imports(self, hospital_id: UUID) -> list[LabCatalogueImport]: ...

    @abstractmethod
    def save_import(self, import_record: LabCatalogueImport, *, expected_version: int) -> None: ...
