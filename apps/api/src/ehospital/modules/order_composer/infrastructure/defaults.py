from __future__ import annotations

from uuid import UUID

from ..domain.ports import FeatureFlags, PaymentGate


class SettingsFeatureFlags(FeatureFlags):
    def __init__(self, values: dict[str, bool] | None = None) -> None:
        # Phase 2.6 delivers the order composer; flags allow an operator to disable
        # a modality explicitly through settings/environment.
        self._values = values or {"orders.lab": True, "orders.radiology": True}

    def enabled(self, name: str, *, hospital_id: UUID, branch_id: UUID | None = None) -> bool:
        return self._values.get(name, False)


class DefaultPaymentGate(PaymentGate):
    """Safe boundary adapter: no billing side effects until a billing provider is commissioned."""

    def authorize(self, *, order_id: UUID, amount_minor: int, currency: str) -> str:
        if amount_minor < 0 or not currency.strip():
            raise ValueError("invalid payment authorization request")
        return f"PENDING:{order_id}"
