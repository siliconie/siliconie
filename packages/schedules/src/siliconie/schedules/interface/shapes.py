"""How timetables and departures are shown. Amounts are decimal strings."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e
from ..domain import rules


def _amounts(value: dict) -> dict[str, str]:
    return {k: str(v) for k, v in value.items()}


def timetable(t: e.Timetable) -> dict[str, Any]:
    return {"id": t.id, "place": t.container_id, "service": t.service, "name": t.name, "origin": t.origin,
            "destination": t.destination, "weekdays": t.weekdays, "times": t.times, "time_zone": t.time_zone,
            "minutes": t.minutes, "capacity": _amounts(t.capacity), "asset": t.asset_id, "starts_on": t.starts_on,
            "ends_on": t.ends_on, "public": t.public, "active": t.active}


def departure(d: e.Departure, *, public: bool = False) -> dict[str, Any]:
    """``public`` shows only the region and district of where it leaves from and goes to."""
    where = (lambda a: {k: a.get(k) for k in ("country", "region", "district", "label") if a.get(k)}) if public \
        else (lambda a: a)
    return {"id": d.id, "place": d.container_id, "service": d.service, "origin": where(d.origin),
            "destination": where(d.destination), "departs_at": d.departs_at, "arrives_at": d.arrives_at,
            "capacity": _amounts(d.capacity), "room": _amounts(rules.room(d)), "status": d.status,
            "public": d.public, "timetable": d.timetable_id, "note": d.note}


def named(found: Any, *fields: str) -> Any:
    """Adds each place's name beside its id (``<field>_name``), where the platform keeps places: one lookup."""
    from siliconie.kernel import ConfigurationError, registry

    try:
        registry.contract("container.store")  # declared only where the container package is installed
    except ConfigurationError:
        return found
    from siliconie.container.interface import api as containers

    add = getattr(containers, "with_names", None)
    return add(found, *fields) if add else found
