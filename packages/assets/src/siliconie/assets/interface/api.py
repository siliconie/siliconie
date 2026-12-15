"""What other packages may use of assets. Kinds are types under ``assets.asset`` (``assets.vehicle``,
``assets.vessel``, ``assets.aircraft``, ``assets.machine``, and any a package declares with
``TypeSpec("mypackage.crane", extends="assets.asset", parent_version=1)``).

    from siliconie.kernel import Invalid
    from siliconie.assets.interface import api as assets

    van = assets.add(place, assets.VEHICLE, {"identifier": "T 123 ABC", "mode": "road", "capacity_kg": "800"})
    assets.change(van["id"], {"status": "maintenance"})
    assets.of_place(place, [assets.VEHICLE], retired=False)
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import keeping
from ..domain.entities import (AIRCRAFT, ASSET, AVAILABLE, IN_USE, MACHINE, MAINTENANCE, MODES,  # noqa: F401
                               RETIRED, VESSEL, VEHICLE)
from . import shapes


def kinds() -> list[str]:
    return keeping.kinds()


def asset(asset_id: Any) -> dict[str, Any] | None:
    """An asset, or None."""
    try:
        return shapes.asset(keeping.get(asset_id))
    except Exception:
        return None


def add(place: UUID, kind: str, given: dict[str, Any], *, asset_id: UUID | None = None) -> dict[str, Any]:
    """Add an asset to a place. Raises Invalid naming a wrong field, NotFound for an unknown kind."""
    return shapes.asset(keeping.add(place, kind, given, asset_id=asset_id))


def change(asset_id: Any, given: dict[str, Any], place: UUID | None = None) -> dict[str, Any]:
    """Change an asset (of ``place``, when given): any of its fields, ``kind`` and ``status`` included."""
    return shapes.asset(keeping.change(asset_id, given, place))


def of_place(place: UUID, kinds_: list[str] | None = None, *, retired: bool = True) -> list[dict[str, Any]]:
    return [shapes.asset(a) for a in keeping.of_place(place, kinds_, retired=retired)]
