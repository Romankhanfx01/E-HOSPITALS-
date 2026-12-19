"""Identity re-export of the shared authenticated principal."""

from __future__ import annotations

from ehospital.shared.principal import PRIVILEGED_ROLE_CODES, ActingUser

__all__ = ["ActingUser", "PRIVILEGED_ROLE_CODES"]
