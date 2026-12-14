"""Geo for people (``member``): the addresses they save."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import book
from ..domain import entities as e

MEMBER = ["member"]
KEEP = "geo.address.keep"
PERMISSIONS = [KEEP]


def shape(a: e.SavedAddress) -> dict[str, Any]:
    return {"id": a.id, "label": a.label, "address": a.address, "default": a.default, "updated_at": a.updated_at}


@dataclass
class Nothing:
    pass


@query("geo.address.list", permission=KEEP, audiences=MEMBER)
def address_list(ctx: Context, data: Nothing) -> list[dict[str, Any]]:
    """The addresses you saved, the default first."""
    return [shape(a) for a in book.mine(ctx)]


@dataclass
class Add:
    address: dict
    label: str = ""
    default: bool = False


@command("geo.address.add", permission=KEEP, audiences=MEMBER)
def address_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Save an address to use again. The first one saved is the default."""
    return shape(book.add(ctx, data.label, data.address, data.default))


@dataclass
class Update:
    id: UUID
    label: str | None = None
    address: dict | None = None
    default: bool | None = None


@command("geo.address.update", permission=KEEP, audiences=MEMBER)
def address_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change a saved address, or make it the default."""
    return shape(book.update(ctx, data.id, label=data.label, address=data.address, default=data.default))


@dataclass
class ById:
    id: UUID


@command("geo.address.remove", permission=KEEP, audiences=MEMBER)
def address_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Forget a saved address."""
    book.remove(ctx, data.id)
    return {"removed": data.id}


OPERATIONS = [address_list, address_add, address_update, address_remove]
