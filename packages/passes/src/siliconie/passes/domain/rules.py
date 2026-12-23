"""Rules about passes, free of storage: making and reading codes, and whether a pass opens a door now."""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def new_code() -> str:
    """Twelve characters from 31, about 59 bits: not guessable, and easy to read out or type."""
    return "".join(secrets.choice(e.ALPHABET) for _ in range(e.CODE_LENGTH))


def clean(code: Any) -> str:
    """A code as typed or scanned: capitals, with spaces and dashes dropped."""
    return str(code or "").upper().replace("-", "").replace(" ", "").strip()[:40]


def shown(code: str) -> str:
    """How a code is printed: in groups of four."""
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def gates(value: Any) -> list[str] | None:
    if not value:
        return None
    out = []
    for g in value:
        name = text(g, "gates", 60, needed=True)
        if name not in out:
            out.append(name)
    if len(out) > 50:
        raise Rejected("gates", "too_many_gates")
    return out


def judge(p: e.Pass, at: datetime, gate: str) -> str:
    """What a door makes of a pass now."""
    if p.status == e.REVOKED:
        return e.CANCELLED
    if p.valid_from is not None and at < p.valid_from:
        return e.TOO_EARLY
    if p.valid_until is not None and at > p.valid_until:
        return e.EXPIRED
    if p.gates and gate and gate not in p.gates:
        return e.WRONG_GATE
    if p.status == e.USED or p.uses >= p.uses_allowed:
        return e.ALREADY_USED
    return e.ADMITTED
