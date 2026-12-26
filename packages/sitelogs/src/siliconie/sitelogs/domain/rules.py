"""Checks on what people give, free of storage."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Rejected


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def _num(value: Any, name: str, most: float, *, whole: bool = False) -> float:
    try:
        n = float(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        raise Rejected(name, "invalid_log_entry") from None
    if n < 0 or n > most or (whole and n != int(n)):
        raise Rejected(name, "invalid_log_entry")
    return int(n) if whole else round(n, 1)


def _rows(value: Any, name: str, most: int = 100) -> list[dict]:
    if not isinstance(value, list) or len(value) > most or any(not isinstance(x, dict) for x in value):
        raise Rejected(name, "invalid_log_entry")
    return value


def weather(value: Any) -> dict:
    if not isinstance(value, dict):
        raise Rejected("weather", "invalid_log_entry")
    out: dict[str, Any] = {}
    for part in ("morning", "afternoon"):
        if value.get(part):
            w = str(value[part]).strip().lower()
            if w not in e.WEATHER:
                raise Rejected("weather", "invalid_weather")
            out[part] = w
    if value.get("rain_mm") not in (None, ""):
        out["rain_mm"] = _num(value["rain_mm"], "weather", 1000)
    if value.get("temperature") not in (None, ""):
        try:
            t = float(Decimal(str(value["temperature"])))
        except (InvalidOperation, ValueError):
            raise Rejected("weather", "invalid_log_entry") from None
        if not -30 <= t <= 60:
            raise Rejected("weather", "invalid_log_entry")
        out["temperature"] = round(t, 1)
    return out


def workforce(value: Any) -> list[dict]:
    return [{"trade": text(x.get("trade"), "workforce", 60, needed=True).lower(),
             "count": _num(x.get("count"), "workforce", 10_000, whole=True),
             "company": text(x.get("company"), "workforce", 120)} for x in _rows(value, "workforce")]


def equipment(value: Any) -> list[dict]:
    return [{"name": text(x.get("name"), "equipment", 120, needed=True),
             "hours": _num(x.get("hours") or 0, "equipment", 24),
             "idle_hours": _num(x.get("idle_hours") or 0, "equipment", 24)} for x in _rows(value, "equipment")]


def work(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 100:
        raise Rejected("work", "invalid_log_entry")
    return [text(x, "work", 500, needed=True) for x in value]


def deliveries(value: Any) -> list[dict]:
    return [{"item": text(x.get("item"), "deliveries", 160, needed=True),
             "quantity": text(x.get("quantity"), "deliveries", 40),
             "supplier": text(x.get("supplier"), "deliveries", 120),
             "note": text(x.get("note"), "deliveries", 300)} for x in _rows(value, "deliveries")]


def visitors(value: Any) -> list[dict]:
    return [{"name": text(x.get("name"), "visitors", 120, needed=True),
             "organisation": text(x.get("organisation"), "visitors", 120),
             "purpose": text(x.get("purpose"), "visitors", 200)} for x in _rows(value, "visitors")]


def delays(value: Any) -> list[dict]:
    out = []
    for x in _rows(value, "delays"):
        cause = str(x.get("cause") or "").strip().lower()
        if cause not in e.DELAYS:
            raise Rejected("delays", "invalid_delay_cause")
        out.append({"cause": cause, "hours": _num(x.get("hours") or 0, "delays", 24),
                    "note": text(x.get("note"), "delays", 300)})
    return out


def photos(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 30:
        raise Rejected("photos", "invalid_log_entry")
    try:
        return [str(UUID(str(x))) for x in value]
    except ValueError:
        raise Rejected("photos", "invalid_log_entry") from None


def apply(log: e.Log, given: dict[str, Any]) -> list[str]:
    changed = []
    for part, check in (("weather", weather), ("workforce", workforce), ("equipment", equipment), ("work", work),
                        ("deliveries", deliveries), ("visitors", visitors), ("delays", delays),
                        ("photos", photos)):
        if part in given:
            setattr(log, part, check(given[part]))
            changed.append(part)
    if "notes" in given:
        log.notes = text(given["notes"], "notes", 5000)
        changed.append("notes")
    return changed
