"""Sensitive-field hashing and database-side encryption helpers.

Search hashes use HMAC-SHA256 keyed by SECRET_KEY so the database never stores a
plain identifier and cannot be dictionary-matched without the application secret.
Full values are encrypted with pgcrypto (pgp_sym_encrypt) at the repository layer.
"""

from __future__ import annotations

import hashlib
import hmac

from sqlalchemy import text
from sqlalchemy.orm import Session

from ehospital.config import get_settings


def _field_key() -> bytes:
    secret = get_settings().secret_key
    if not secret:
        raise RuntimeError("SECRET_KEY is required for sensitive-field hashing")
    return secret.encode("utf-8")


def search_hash(value: str) -> bytes:
    """Deterministic keyed hash used for exact-match lookups on identifiers."""
    normalized = value.strip().upper().encode("utf-8")
    return hmac.new(_field_key(), normalized, hashlib.sha256).digest()


def encrypt_field(session: Session, value: str) -> bytes:
    result = session.execute(
        text("SELECT pgp_sym_encrypt(:value, :key)"), {"value": value, "key": _field_key().decode()}
    ).scalar_one()
    return bytes(result)


def decrypt_field(session: Session, ciphertext: bytes) -> str:
    result = session.execute(
        text("SELECT pgp_sym_decrypt(:cipher, :key)"),
        {"cipher": ciphertext, "key": _field_key().decode()},
    ).scalar_one()
    return str(result)
