"""Areas a service covers: some regions (and maybe only some districts in them), or a circle round a point.
``covers`` says how closely an area fits an address, so the closest fit can win."""
from __future__ import annotations

from typing import Any, Mapping

from .addresses import point, point_of, text
from .distance import distance_km
from .errors import Rejected

MAX_NAMES = 200
MAX_RADIUS_KM = 20_000.0
NONE, REGION, DISTRICT, CIRCLE = 0, 1, 2, 3  # how closely an area fits: the higher, the closer


def _names(values: Any, field: str) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > MAX_NAMES:
        raise Rejected(field, "invalid")
    return sorted({n for n in (text(v, field, 100) for v in values) if n})


def clean(value: Any, field: str = "area") -> dict[str, Any]:
    """``{"regions": [...], "districts": [...]}``, or ``{"centre": {"lat", "lng"}, "radius_km": n}``."""
    if not isinstance(value, Mapping):
        raise Rejected(field, "invalid_area")
    if value.get("centre") is not None or value.get("radius_km") is not None:
        centre = value.get("centre")
        if not isinstance(centre, Mapping):
            raise Rejected(f"{field}.centre", "required")
        where = point(centre.get("lat"), centre.get("lng"), f"{field}.centre")
        if where is None:
            raise Rejected(f"{field}.centre", "required")
        radius = value.get("radius_km")
        if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not 0 < radius <= MAX_RADIUS_KM:
            raise Rejected(f"{field}.radius_km", "invalid")
        return {"centre": {"lat": where[0], "lng": where[1]}, "radius_km": float(radius)}
    regions = _names(value.get("regions"), f"{field}.regions")
    if not regions:
        raise Rejected(f"{field}.regions", "required")
    return {"regions": regions, "districts": _names(value.get("districts"), f"{field}.districts")}


def _same(a: Any, b: Any) -> bool:
    return str(a or "").strip().casefold() == str(b or "").strip().casefold() and bool(str(a or "").strip())


def covers(area: Mapping[str, Any], address: Mapping[str, Any]) -> int:
    """How closely ``area`` fits ``address``: CIRCLE when the address's point is inside the circle, DISTRICT when
    the area names its district, REGION when it covers the whole region, NONE when it does not cover it."""
    if area.get("centre"):
        where = point_of(address)
        centre = (float(area["centre"]["lat"]), float(area["centre"]["lng"]))
        return CIRCLE if where is not None and distance_km(centre, where) <= float(area["radius_km"]) else NONE
    if not any(_same(r, address.get("region")) for r in area.get("regions") or []):
        return NONE
    districts = area.get("districts") or []
    if not districts:
        return REGION
    return DISTRICT if any(_same(d, address.get("district")) for d in districts) else NONE
