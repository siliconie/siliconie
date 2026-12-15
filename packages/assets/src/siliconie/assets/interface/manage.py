"""Assets for a place's staff (``manage``): add, change and list what the place uses to work."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import keeping
from . import shapes

MANAGE = ["manage"]
KEEP = "assets.manage"
READ = "assets.read"
PERMISSIONS = [KEEP, READ]


@dataclass
class Listing:
    kinds: list[str] = field(default_factory=list)
    retired: bool = False


@query("assets.asset.list", permission=READ, audiences=MANAGE)
def asset_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's assets, by kind and name; retired ones only when asked. Also the kinds there are."""
    return {"items": [shapes.asset(a) for a in keeping.of_place(ctx.container.id, data.kinds or None,
                                                                retired=data.retired)],
            "kinds": keeping.kinds()}


@dataclass
class ById:
    id: UUID


@query("assets.asset.show", permission=READ, audiences=MANAGE)
def asset_show(ctx: Context, data: ById) -> dict[str, Any]:
    return shapes.asset(keeping.get(data.id, ctx.container.id))


@dataclass
class Create:
    kind: str
    name: str = ""
    identifier: str = ""
    mode: str = ""
    capacity_kg: str | None = None
    capacity_m3: str | None = None
    seats: int | None = None
    notes: str = ""


@command("assets.asset.create", permission=KEEP, audiences=MANAGE)
def asset_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Add an asset: its kind (such as assets.vehicle), a name or what identifies it, how it moves, and how much it
    carries."""
    given = {k: v for k, v in vars(data).items() if k != "kind"}
    return shapes.asset(keeping.add(ctx.container.id, data.kind, given))


@dataclass
class Change:
    id: UUID
    name: str | None = None
    identifier: str | None = None
    mode: str | None = None
    capacity_kg: str | None = None
    capacity_m3: str | None = None
    seats: int | None = None
    status: str | None = None  # available, in_use, maintenance or retired
    notes: str | None = None


@command("assets.asset.update", permission=KEEP, audiences=MANAGE)
def asset_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change an asset, or its state: available, in use, in maintenance, or retired."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    return shapes.asset(keeping.change(data.id, given, ctx.container.id))


OPERATIONS = [asset_list, asset_show, asset_create, asset_update]
