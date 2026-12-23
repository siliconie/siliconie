"""Verification's rules, free of storage."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from . import entities as e
from .errors import Refused, Rejected


def title(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        raise Rejected("title", "required")
    if len(text) > 200:
        raise Rejected("title", "too_long")
    return text


def kind(value: Any) -> str:
    if value not in e.KINDS:
        raise Rejected("kind", "invalid_verification_kind")
    return value


def details(value: Any) -> dict[str, Any]:
    """Up to 30 short facts, such as ``{"number": "...", "issuer": "BRELA"}``."""
    if value is None:
        return {}
    if not isinstance(value, Mapping) or len(value) > 30:
        raise Rejected("details", "invalid_verification_details")
    out = {}
    for k, v in value.items():
        if not isinstance(k, str) or not k.strip() or len(k) > 60 or isinstance(v, (dict, list)) or \
                len(str(v)) > 500:
            raise Rejected("details", "invalid_verification_details")
        out[k.strip()] = v
    return out


def checks(value: Any) -> list[dict[str, Any]]:
    out = []
    for c in value or ():
        if not isinstance(c, Mapping) or not str(c.get("check") or "").strip():
            raise Rejected("checks", "invalid_check")
        result = c.get("result", e.PASSED)
        if result not in e.RESULTS:
            raise Rejected("checks", "invalid_check")
        out.append({"check": str(c["check"]).strip()[:300], "result": result, "note": str(c.get("note") or "")[:1000]})
    if len(out) > e.MOST_CHECKS:
        raise Rejected("checks", "too_many_checks")
    return out


def method(value: Any) -> str:
    if value not in e.METHODS:
        raise Rejected("method", "invalid_verification_method")
    return value


def reason(value: Any, field: str = "note") -> str:
    text = str(value or "").strip()
    if len(text) < 5:
        raise Rejected(field, "reason_needed")
    return text[:2000]


def move(claim: e.Claim, status: str, now: datetime) -> None:
    if status not in e.NEXT.get(claim.status, ()):
        raise Refused(f"verification_{claim.status}")
    claim.status = status
    claim.updated_at = now
