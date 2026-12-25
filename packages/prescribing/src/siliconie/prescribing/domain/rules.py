"""Checks on what people give, free of storage."""
from __future__ import annotations

import math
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


def _number(value: Any, *, whole: bool = False, most: float = 10_000) -> float | None:
    if value in (None, ""):
        return None
    try:
        n = float(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        raise Rejected("items", "invalid_prescription_item") from None
    if n <= 0 or n > most or (whole and n != int(n)):
        raise Rejected("items", "invalid_prescription_item")
    return n


def items(given: Any) -> list[dict]:
    """Each: a medicine and strength, form, how much a dose is (``per_dose``), the route, how many times a day,
    for how many days, the quantity to hand out (worked out when not given), instructions, and the inventory
    ``variant`` it comes from, when the pharmacy keeps stock there."""
    if not isinstance(given, list) or not given:
        raise Rejected("items", "invalid_prescription_item")
    if len(given) > 20:
        raise Rejected("items", "too_many")
    out = []
    for i, x in enumerate(given):
        if not isinstance(x, dict):
            raise Rejected("items", "invalid_prescription_item")
        form = str(x.get("form") or "tablet").strip().lower()
        route = str(x.get("route") or "oral").strip().lower()
        if form not in e.FORMS or route not in e.ROUTES:
            raise Rejected("items", "invalid_prescription_item")
        per_dose = _number(x.get("per_dose") or 1, most=100)
        times = _number(x.get("times_a_day"), whole=True, most=24)
        days = _number(x.get("days"), whole=True, most=365)
        quantity = _number(x.get("quantity"), most=10_000)
        if quantity is None:
            if times is None or days is None:
                raise Rejected("items", "say_how_much")
            quantity = math.ceil(per_dose * times * days) if form in ("tablet", "capsule", "sachet") else 1
        variant = x.get("variant")
        if variant not in (None, ""):
            try:
                variant = str(UUID(str(variant)))
            except ValueError:
                raise Rejected("items", "invalid_prescription_item") from None
        out.append({"item": i, "medicine": text(x.get("medicine"), "items", 120, needed=True),
                    "strength": text(x.get("strength"), "items", 40), "form": form, "route": route,
                    "per_dose": per_dose, "times_a_day": times, "days": days, "quantity": quantity,
                    "instructions": text(x.get("instructions"), "items", 300), "variant": variant or None,
                    "dispensed": 0.0})
    return out


def allergic(medicines: list[str], allergies: list[dict]) -> list[str]:
    """The allergies on record that a medicine's name matches, either way round (Amoxicillin and penicillin
    do not match: the record should name what they react to as it is prescribed)."""
    found = []
    for a in allergies:
        sub = str(a.get("substance") or "").strip().lower()
        if len(sub) < 3:
            continue
        for m in medicines:
            low = m.lower()
            if sub in low or low in sub:
                found.append(f"{a.get('substance')} ({a.get('severity', '')})")
    return sorted(set(found))


def lines(given: Any, prescribed: list[dict]) -> list[dict]:
    if not isinstance(given, list) or not given:
        raise Rejected("lines", "invalid_dispense_line")
    out = []
    for x in given:
        try:
            i = int(x.get("item"))
            q = float(Decimal(str(x.get("quantity"))))
        except (TypeError, ValueError, InvalidOperation, AttributeError):
            raise Rejected("lines", "invalid_dispense_line") from None
        if not 0 <= i < len(prescribed) or q <= 0:
            raise Rejected("lines", "invalid_dispense_line")
        left = prescribed[i]["quantity"] - prescribed[i]["dispensed"]
        if q > left + 1e-9:
            raise Rejected("lines", "more_than_prescribed")
        out.append({"item": i, "quantity": q})
    return out
