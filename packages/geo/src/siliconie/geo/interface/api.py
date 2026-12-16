"""What other packages may use of geo: check an address, show its public part, measure, and see whether an area
covers an address. Each raises the kernel's ``Invalid`` (naming the field) when given something wrong.

    from siliconie.geo.interface import api as geo

    where = geo.address(given.get("destination"), "destination")
    geo.covers({"regions": ["Dar es Salaam"]}, where)   # 0 when not, higher the closer the fit
"""
from __future__ import annotations

from typing import Any, Mapping
from uuid import UUID

from ..application.ports import refusals, store
from ..domain import addresses as _addresses
from ..domain import areas as _areas
from ..domain import distance as _distance
from ..domain import places as _places
from ..domain.areas import CIRCLE, DISTRICT, NONE, REGION  # noqa: F401  how closely an area fits

FIELDS = _addresses.FIELDS


def address(value: Any, field: str = "address", *, required: bool = True) -> dict[str, Any]:
    """An address checked and tidied: ``label, country, region, district, ward, street, notes, lat, lng``."""
    with refusals():
        return _addresses.clean(value, field, required=required)


def public(value: Mapping[str, Any]) -> dict[str, Any]:
    """The part of an address anyone may see: country, region and district."""
    return _addresses.public(value)


def point(lat: Any, lng: Any, field: str = "") -> tuple[float, float] | None:
    """A checked (lat, lng), or None when neither is given."""
    with refusals():
        return _addresses.point(lat, lng, field)


def point_of(value: Mapping[str, Any]) -> tuple[float, float] | None:
    return _addresses.point_of(value)


def rough_point(value: Mapping[str, Any]) -> tuple[float, float] | None:
    """The middle of the address's district or region (Tanzania), for an address with no point of its own."""
    return _places.rough_point(value)


def where(value: Mapping[str, Any]) -> tuple[tuple[float, float] | None, bool]:
    """The address's own point and True; else a rough one and False; else (None, False)."""
    found = _addresses.point_of(value)
    return (found, True) if found is not None else (_places.rough_point(value), False)


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return _distance.distance_km(a, b)


def box(centre: tuple[float, float], km: float) -> tuple[float, float, float, float]:
    """South, north, west, east: every point within ``km`` of ``centre`` is inside."""
    return _distance.box(centre, km)


def area(value: Any, field: str = "area") -> dict[str, Any]:
    """An area checked: ``{"regions", "districts"}`` or ``{"centre": {"lat", "lng"}, "radius_km"}``."""
    with refusals():
        return _areas.clean(value, field)


def covers(area_value: Mapping[str, Any], value: Mapping[str, Any]) -> int:
    """How closely an area fits an address: NONE, REGION, DISTRICT or CIRCLE (the higher, the closer)."""
    return _areas.covers(area_value, value)


def saved(owner: UUID, address_id: UUID) -> dict[str, Any] | None:
    """One of a person's saved addresses, or None when it is not theirs."""
    found = store().addresses.get(address_id)
    return dict(found.address) if found is not None and found.owner_id == owner else None
