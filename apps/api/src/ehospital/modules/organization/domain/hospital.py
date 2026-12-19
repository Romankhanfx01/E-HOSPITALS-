"""Hospital tenant profile and versioned settings (ADM-001)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ALLOWED_CHANNELS = frozenset({"INAPP", "SMS", "EMAIL", "WHATSAPP"})
_ALLOWED_RECEIPT_FORMATS = frozenset({"80mm", "A4"})
_SETTING_KEYS = frozenset(
    {
        "date_format",
        "invoice_format",
        "receipt_format",
        "token_prefix",
        "notification_channels",
        "queue_priority_categories",
    }
)


def _require_text(value: str, field_name: str, max_length: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} is required")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters")
    return cleaned


def _optional_text(value: str | None, field_name: str, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters")
    return cleaned


@dataclass(frozen=True, slots=True)
class HospitalSettings:
    """Validated hospital settings. Unknown keys are rejected."""

    date_format: str = "DD-MMM-YYYY"
    invoice_format: str = "A4"
    receipt_format: str = "80mm"
    token_prefix: str = "T"
    notification_channels: tuple[str, ...] = ("INAPP",)
    queue_priority_categories: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.date_format != "DD-MMM-YYYY":
            raise ValueError("date_format must be DD-MMM-YYYY")
        if self.invoice_format != "A4":
            raise ValueError("invoice_format must be A4")
        if self.receipt_format not in _ALLOWED_RECEIPT_FORMATS:
            raise ValueError("receipt_format must be 80mm or A4")
        if not re.fullmatch(r"[A-Z]{1,4}", self.token_prefix):
            raise ValueError("token_prefix must be 1-4 uppercase letters")
        channels = tuple(dict.fromkeys(self.notification_channels))
        if any(channel not in _ALLOWED_CHANNELS for channel in channels):
            raise ValueError("notification_channels contains an unknown channel")
        categories = tuple(dict.fromkeys(self.queue_priority_categories))
        if any(not re.fullmatch(r"[A-Z_]{2,30}", cat) for cat in categories):
            raise ValueError("queue_priority_categories must be uppercase codes")
        object.__setattr__(self, "notification_channels", channels)
        object.__setattr__(self, "queue_priority_categories", categories)

    def to_dict(self) -> dict[str, object]:
        return {
            "date_format": self.date_format,
            "invoice_format": self.invoice_format,
            "receipt_format": self.receipt_format,
            "token_prefix": self.token_prefix,
            "notification_channels": list(self.notification_channels),
            "queue_priority_categories": list(self.queue_priority_categories),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> HospitalSettings:
        unknown = set(raw) - _SETTING_KEYS
        if unknown:
            raise ValueError(f"Unknown settings keys: {', '.join(sorted(unknown))}")
        channels = raw.get("notification_channels", ["INAPP"])
        categories = raw.get("queue_priority_categories", [])
        if not isinstance(channels, list) or not all(isinstance(c, str) for c in channels):
            raise ValueError("notification_channels must be a list of strings")
        if not isinstance(categories, list) or not all(isinstance(c, str) for c in categories):
            raise ValueError("queue_priority_categories must be a list of strings")
        return cls(
            date_format=str(raw.get("date_format", "DD-MMM-YYYY")),
            invoice_format=str(raw.get("invoice_format", "A4")),
            receipt_format=str(raw.get("receipt_format", "80mm")),
            token_prefix=str(raw.get("token_prefix", "T")),
            notification_channels=tuple(channels),
            queue_priority_categories=tuple(categories),
        )


@dataclass(slots=True)
class Hospital:
    id: UUID
    code: str
    name: str
    legal_name: str | None = None
    timezone: str = "Asia/Karachi"
    currency_code: str = "PKR"
    status: str = "ACTIVE"
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    logo_url: str | None = None
    registration_no: str | None = None
    licence_no: str | None = None
    settings: HospitalSettings = field(default_factory=HospitalSettings)
    settings_version: int = 1
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def apply_profile(
        self,
        *,
        name: str,
        legal_name: str | None,
        timezone: str,
        currency_code: str,
        address: str | None,
        phone: str | None,
        email: str | None,
        website: str | None,
        logo_url: str | None,
        registration_no: str | None,
        licence_no: str | None,
    ) -> None:
        self.name = _require_text(name, "name", 200)
        self.legal_name = _optional_text(legal_name, "legal_name", 250)
        self.timezone = self._valid_timezone(timezone)
        currency = currency_code.strip().upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError("currency_code must be a 3-letter ISO code")
        self.currency_code = currency
        address_clean = _optional_text(address, "address", 500)
        self.address = address_clean
        self.phone = _optional_text(phone, "phone", 40)
        email_clean = _optional_text(email, "email", 254)
        if email_clean is not None and not _EMAIL.fullmatch(email_clean):
            raise ValueError("email is not a valid address")
        self.email = email_clean
        website_clean = _optional_text(website, "website", 254)
        if website_clean is not None and not website_clean.startswith(("http://", "https://")):
            raise ValueError("website must start with http:// or https://")
        self.website = website_clean
        self.logo_url = _optional_text(logo_url, "logo_url", 500)
        self.registration_no = _optional_text(registration_no, "registration_no", 120)
        self.licence_no = _optional_text(licence_no, "licence_no", 120)
        self.updated_at = datetime.now(UTC)

    @staticmethod
    def _valid_timezone(value: str) -> str:
        cleaned = value.strip()
        try:
            ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return cleaned

    def apply_settings(self, new_settings: HospitalSettings) -> None:
        """Versioned settings change; history rows are written by the repository."""
        self.settings = new_settings
        self.settings_version += 1
        self.updated_at = datetime.now(UTC)

    def settings_snapshot(self) -> HospitalSettings:
        """Immutable copy of the settings effective now (for printed documents)."""
        return replace(self.settings)
