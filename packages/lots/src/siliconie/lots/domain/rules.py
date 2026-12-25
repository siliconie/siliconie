"""Lot rules: quantities, codes, and sealing each history entry with the one before."""
from __future__ import annotations

import hashlib
import json
import secrets
from decimal import Decimal, InvalidOperation
from typing import Any

from .entities import Event
from .errors import Rejected

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def qty(value: Any, name: str, *, zero: bool = False) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.001"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or (out == 0 and not zero) or out > Decimal("1000000000000"):
        raise Rejected(name, "invalid_lot_quantity")
    return out


def code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(10))


def seal(x: Event) -> str:
    body = {"lot": str(x.lot_id), "seq": x.seq, "kind": x.kind, "at": x.at.isoformat(),
            "by": str(x.by) if x.by else "", "data": x.data, "note": x.note, "prev": x.prev}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def problems(history: list[Event]) -> list[str]:
    """Where a lot's history doesn't hold together: an entry missing, out of order, or changed after it was sealed."""
    out, prev = [], ""
    for i, x in enumerate(history, start=1):
        if x.seq != i:
            out.append(f"entry {i}: out of order")
        if x.prev != prev:
            out.append(f"entry {i}: doesn't follow the one before")
        if seal(x) != x.hash:
            out.append(f"entry {i}: changed after it was recorded")
        prev = x.hash
    return out
