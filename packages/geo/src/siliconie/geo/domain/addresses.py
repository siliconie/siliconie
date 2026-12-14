"""Addresses: a name for the place, country, region, district, ward, street, notes, and a point on the map. Every
package that keeps an address checks it here, so they all read alike."""
from __future__ import annotations

from typing import Any, Mapping

from .errors import Rejected

FIELDS = ("label", "country", "region", "district", "ward", "street", "notes")
PUBLIC = ("country", "region", "district")  # what may be shown to anyone: no street, notes or point
MAX_TEXT = 200


def text(value: Any, field: str, limit: int = MAX_TEXT, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def coordinate(value: Any, field: str, limit: float) -> float | None:
    """A latitude (``limit`` 90) or longitude (180), or None when not given."""
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = float(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid") from None
    if found != found or abs(found) > limit:  # NaN is not a place
        raise Rejected(field, "invalid")
    return found


def point(lat: Any, lng: Any, field: str = "") -> tuple[float, float] | None:
    """Both halves of a point, or neither."""
    prefix = f"{field}." if field else ""
    a, b = coordinate(lat, f"{prefix}lat", 90), coordinate(lng, f"{prefix}lng", 180)
    if (a is None) != (b is None):
        raise Rejected(f"{prefix}lat" if a is None else f"{prefix}lng", "required")
    return None if a is None else (a, b)


def clean(value: Any, field: str = "address", *, required: bool = True) -> dict[str, Any]:
    """An address as kept: its texts tidied and the point checked. A required address needs at least a region,
    district or street, so somebody can find it."""
    if not value:
        if required:
            raise Rejected(field, "required")
        return {}
    if not isinstance(value, Mapping):
        raise Rejected(field, "invalid")
    out: dict[str, Any] = {}
    for k in FIELDS:
        found = text(value.get(k), f"{field}.{k}")
        if found:
            out[k] = found
    where = point(value.get("lat"), value.get("lng"), field)
    if where is not None:
        out["lat"], out["lng"] = where
    if required and not (out.get("region") or out.get("district") or out.get("street")):
        raise Rejected(f"{field}.region", "required")
    return out


def public(address: Mapping[str, Any]) -> dict[str, Any]:
    """What anyone may see of an address: its country, region and district."""
    return {k: address[k] for k in PUBLIC if address.get(k)}


def point_of(address: Mapping[str, Any]) -> tuple[float, float] | None:
    lat, lng = address.get("lat"), address.get("lng")
    return None if lat is None or lng is None else (float(lat), float(lng))
