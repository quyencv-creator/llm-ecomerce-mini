"""PII masking (ARCHITECTURE §11, data/policies/bao-mat-du-lieu.md). Pure functions."""

from __future__ import annotations

import re


def mask_phone(phone: str | None) -> str | None:
    """0912345678 -> 0912***678 (keeps carrier prefix + last 3 for caller verification)."""
    if not phone:
        return phone
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 7:
        return "***"
    return f"{digits[:4]}***{digits[-3:]}"


def mask_email(email: str | None) -> str | None:
    """user123@example.com -> u***@example.com"""
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    return f"{local[:1]}***@{domain}"


def apply_pii_policy(record: dict, permissions: frozenset[str]) -> dict:
    """Mask phone/email fields in place unless the caller has pii:read; adds a `pii_masked` flag."""
    if "pii:read" in permissions:
        record["pii_masked"] = False
        return record
    for key in list(record):
        if key.endswith("phone"):
            record[key] = mask_phone(record[key])
        elif key.endswith("email"):
            record[key] = mask_email(record[key])
    record["pii_masked"] = True
    return record
