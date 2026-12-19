"""Public contract of the Identity module for other modules and the API layer.

Other modules may import only from this file (or identity domain contracts they
own), never from identity internals.
"""

from __future__ import annotations

from ehospital.modules.identity.api.dependencies import (
    CurrentUser,
    enforce_permission,
    get_audit_writer,
    get_current_user,
    get_db,
    require_permissions,
)
from ehospital.modules.identity.application.actor import ActingUser

__all__ = [
    "ActingUser",
    "CurrentUser",
    "enforce_permission",
    "get_audit_writer",
    "get_current_user",
    "get_db",
    "require_permissions",
]
