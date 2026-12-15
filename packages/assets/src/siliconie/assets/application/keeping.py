"""A place's assets: added, changed, and found. Writes take the place and the fields, so other packages (such as
logistics for its vehicles) keep their assets here as well as people do through assets' own operations."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import NotFound, new_id, types

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, now, refusals, store


def kinds() -> list[str]:
    """Every kind of asset: the concrete types under ``assets.asset``."""
    return types.descendants(e.ASSET, concrete=True)


def _kind(value: Any) -> str:
    if value not in kinds():
        raise NotFound(code="asset_kind_unknown")
    return value


def get(asset_id: Any, place: UUID | None = None) -> e.Asset:
    """An asset, of ``place`` when one is given."""
    try:
        found = store().assets.get(as_uuid(asset_id))
    except ValueError:
        found = None
    if found is None or (place is not None and found.container_id != place):
        raise NotFound(code="asset_not_found")
    return found


def _apply(a: e.Asset, given: dict[str, Any]) -> None:
    with refusals():
        if "name" in given:
            a.name = rules.text(given["name"], "name", 120, required=True)
        if "identifier" in given:
            a.identifier = rules.text(given["identifier"], "identifier", 60)
        if "mode" in given:
            a.mode = rules.mode(a.kind, given["mode"])
        for k in ("capacity_kg", "capacity_m3"):
            if k in given:
                setattr(a, k, rules.capacity(given[k], k))
        if "seats" in given:
            a.seats = rules.seats(given["seats"])
        if "status" in given:
            a.status = rules.status(given["status"])
        if "notes" in given:
            a.notes = rules.text(given["notes"], "notes", 1000)


def add(place: UUID, kind: str, given: dict[str, Any], *, asset_id: UUID | None = None) -> e.Asset:
    a = e.Asset(id=asset_id or new_id(), container_id=place, kind=_kind(kind), name="", created_at=now())
    _apply(a, {"mode": "", **given, "name": given.get("name") or given.get("identifier") or ""})
    a.updated_at = a.created_at
    store().assets.add(a)
    return a


def change(asset_id: Any, given: dict[str, Any], place: UUID | None = None) -> e.Asset:
    a = get(asset_id, place)
    if "kind" in given and given["kind"] != a.kind:
        a.kind = _kind(given["kind"])
        given = {"mode": a.mode if a.mode in e.MODES.get(a.kind, (a.mode,)) else "", **given}
    _apply(a, given)
    a.updated_at = now()
    store().assets.save(a)
    return a


def of_place(place: UUID, kinds_: list[str] | None = None, *, retired: bool = True) -> list[e.Asset]:
    return store().assets.of(place, kinds_, retired=retired)
