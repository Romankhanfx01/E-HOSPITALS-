"""Synthetic test environment, set before application modules are imported."""

from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://ehospital:ehospital@localhost:5432/ehospital_test",
)
os.environ.setdefault("MINIO_ACCESS_KEY", "synthetic-test-access-key")
os.environ.setdefault("SECRET_KEY", "synthetic-test-secret-key-not-for-production")
os.environ.setdefault("JWT_SECRET_KEY", "synthetic-test-jwt-secret-key-not-for-production")
