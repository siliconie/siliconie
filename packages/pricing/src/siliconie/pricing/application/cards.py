"""A place's rate card: its rates, and what a service costs to an address. Writes take the place and the fields, so
other packages (such as logistics for its delivery zones) keep their rates here as well as staff do."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.geo.interface import api as geo
from siliconie.kernel import NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from .ports import as_uuid, now, refusals, store


def get(rate_id: Any, place: UUID | None = None) -> e.Rate:
    try:
        found = store().rates.get(as_uuid(rate_id))
    except ValueError:
        found = None
    if found is None or (place is not None and found.container_id != place):
        raise NotFound(code="rate_not_found")
    return found


def _apply(r: e.Rate, given: dict[str, Any]) -> None:
    if "area" in given:
        r.area = geo.area(given["area"])
    with refusals():
        if "service" in given:
            r.service = rules.service(given["service"])
        if "name" in given:
            r.name = rules.text(given["name"], "name", 120, required=True)
        if "currency" in given:
            r.currency = rules.currency(given["currency"])
        for k in ("base", "per_kg", "per_km", "minimum"):
            if k in given:
                setattr(r, k, rules.money(given[k], k))
        if "free_over" in given:
            r.free_over = rules.money(given["free_over"], "free_over", optional=True)
        if "surcharges" in given:
            r.surcharges = rules.surcharges(given["surcharges"])
        if "eta_days" in given:
            r.eta_days = rules.eta_days(given["eta_days"])
    if "active" in given:
        r.active = bool(given["active"])


def add(place: UUID, service: str, given: dict[str, Any], *, rate_id: UUID | None = None) -> e.Rate:
    r = e.Rate(id=rate_id or new_id(), container_id=place, service="", name="", area={})
    _apply(r, {"name": "", "area": None, "currency": "TZS", **given, "service": service})
    r.updated_at = now()
    store().rates.add(r)
    return r


def change(rate_id: Any, given: dict[str, Any], place: UUID | None = None) -> e.Rate:
    r = get(rate_id, place)
    _apply(r, {k: v for k, v in given.items() if k != "service"})
    r.updated_at = now()
    store().rates.save(r)
    return r


def remove(rate_id: Any, place: UUID | None = None) -> None:
    store().rates.delete(get(rate_id, place).id)


def of_place(place: UUID, service: str = "") -> list[e.Rate]:
    return store().rates.of(place, service)


def quote(place: UUID, service: str, to: dict[str, Any], *, weight_grams: int = 0, value: Decimal = e.ZERO,
          currency: str = "", distance_km: float | None = None, extras: Any = None) -> dict[str, Any] | None:
    """What the place charges for the service to an address: the active rates whose area fits it most closely (a
    circle round a point before a district, a district before a whole region), and the cheapest of those. None
    when no rate covers the address."""
    fits = [(geo.covers(r.area, to), r) for r in store().rates.of(place, service)
            if r.active and (not currency or r.currency == currency)]
    best = max((fit for fit, _ in fits), default=geo.NONE)
    if best == geo.NONE:
        return None
    fits = [r for fit, r in fits if fit == best]
    asked = [str(a) for a in extras] if isinstance(extras, (list, tuple)) else extras
    with refusals():
        if asked:  # rates that cannot add an extra asked for are left out, unless none can
            able = [r for r in fits if _offers(r, asked)]
            fits = able or fits
        priced = [(rules.price(r, weight_grams, value, distance_km, rules.extras(r, asked)), r) for r in fits]
    (fee, lines), rate = min(priced, key=lambda x: (x[0][0], str(x[1].id)))
    return {"rate": rate.id, "name": rate.name, "fee": fee, "currency": rate.currency, "eta_days": rate.eta_days,
            "lines": lines, "extras": [s["label"] for s in rate.surcharges if s.get("optional")],
            "chosen": rules.extras(rate, asked)}


def _offers(rate: e.Rate, asked: Any) -> bool:
    try:
        rules.extras(rate, asked)
        return True
    except Rejected:
        return False
