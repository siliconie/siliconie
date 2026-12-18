"""Inventory items as things to list, where inventory is installed. An item published in a place that lists things
on its own goes into its shop; changes to the item, its prices and its stock keep the listing fresh; an archived
item is hidden until it is published again."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, on, plugin
from siliconie.kernel.isolation import system_context

from siliconie.inventory.interface import api as inventory

from ..application import listings
from ..application.ports import SourceType
from ..domain import entities as e

TYPE = "inventory.item"
CATALOGUE = "inventory.catalogue"


def _money(value: Any) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


@plugin("inventory_item", default=True)
class Items(SourceType):
    type = TYPE

    def snapshot(self, source_id: str) -> e.Snapshot | None:
        try:
            found = inventory.describe(UUID(str(source_id)))
        except ValueError:
            return None
        if found is None:
            return None
        variants = found.get("variants") or []
        barcode = next((v.get("barcode") for v in variants if v.get("barcode")), "") if len(variants) == 1 else ""
        available = found.get("available")
        return e.Snapshot(
            place=found["place"], title=found["title"], kind=found["kind"],
            summary=str(found.get("description") or "")[:2000], pictures=[str(p) for p in found.get("pictures") or []],
            currency=found.get("currency") or "", price=_money(found.get("price")),
            price_to=_money(found.get("price_to")), category=list(found.get("category_path") or []),
            tags=list(found.get("tags") or []), brand=found.get("brand") or "", unit=found.get("unit") or "",
            barcode=barcode or "", attributes=dict(found.get("attributes") or {}),
            available=None if available is None else any(available.values()),
            listable=found["status"] == "active", link=f"/items/{found['id']}",
            action={"via": "commerce", "item": str(found["id"])}, media=list(found.get("media") or []))

    def can_list(self, ctx: Context, source_id: str) -> bool:
        return allowed(ctx, CATALOGUE)


@on("inventory.item.published")
def published(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        listings.auto_list(there, TYPE, str(event.item))


def _refresh(event: Any) -> None:
    listings.refresh(TYPE, str(event.item))


@on("inventory.item.changed")
def changed(ctx: Context, event: Any) -> None:
    _refresh(event)


@on("inventory.item.archived")
def archived(ctx: Context, event: Any) -> None:
    _refresh(event)


@on("inventory.price.changed")
def repriced(ctx: Context, event: Any) -> None:
    _refresh(event)


@on("inventory.stock.out")
def ran_out(ctx: Context, event: Any) -> None:
    _refresh(event)


@on("inventory.stock.moved")
def moved(ctx: Context, event: Any) -> None:
    if event.kind != "opening":
        _refresh(event)


PLUGINS = [Items]
LISTENERS = [published, changed, archived, repriced, ran_out, moved]
