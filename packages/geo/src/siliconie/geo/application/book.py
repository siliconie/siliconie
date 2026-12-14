"""A person's address book: up to MAX_SAVED addresses, one of them the default."""
from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, NotFound

from ..domain import addresses
from ..domain import entities as e
from .ports import now, refusals, store


def mine(ctx: Context) -> list[e.SavedAddress]:
    return store().addresses.of(ctx.actor.id)


def find(ctx: Context, address_id: Any) -> e.SavedAddress:
    try:
        found = store().addresses.get(address_id if isinstance(address_id, UUID) else UUID(str(address_id)))
    except ValueError:
        found = None
    if found is None or found.owner_id != ctx.actor.id:
        raise NotFound(code="geo_address_not_found")
    return found


def _make_default(ctx: Context, item: e.SavedAddress) -> None:
    store().addresses.clear_default(ctx.actor.id)
    item.default = True


def add(ctx: Context, label: str, address: Any, default: bool = False) -> e.SavedAddress:
    have = mine(ctx)
    if len(have) >= e.MAX_SAVED:
        raise Conflict(code="geo_address_book_full")
    with refusals():
        item = e.SavedAddress(id=uuid4(), owner_id=ctx.actor.id, label=addresses.text(label, "label", 100),
                              address=addresses.clean(address), created_at=now())
    item.updated_at = item.created_at
    if default or not have:
        _make_default(ctx, item)
    store().addresses.add(item)
    return item


def update(ctx: Context, address_id: Any, *, label: Any = None, address: Any = None,
           default: bool | None = None) -> e.SavedAddress:
    item = find(ctx, address_id)
    with refusals():
        if label is not None:
            item.label = addresses.text(label, "label", 100)
        if address is not None:
            item.address = addresses.clean(address)
    if default:
        _make_default(ctx, item)
    item.updated_at = now()
    store().addresses.save(item)
    return item


def remove(ctx: Context, address_id: Any) -> None:
    item = find(ctx, address_id)
    store().addresses.remove(item.id)
    if item.default:
        rest = mine(ctx)
        if rest:
            rest[0].default = True
            store().addresses.save(rest[0])
