"""A place's files (the ``manage`` audience), and the internal operations jobs run."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import files
from . import shapes

MANAGE = ["manage"]
FILES = "storage.place.files"
PERMISSIONS = [FILES]
LIMITS = "storage.limits"  # to change the providers, size limit and types a place uses


@dataclass
class Listing(Page):
    purpose: str | None = None  # only files kept for this; "" for people's own uploads


@query("storage.place.list", permission=FILES, audiences=MANAGE)
def listing(ctx: Context, data: Listing) -> dict[str, Any]:
    """Every file stored here, newest first."""
    return page_of(ctx, lambda before, limit: files.page(ctx, before, limit, purpose=data.purpose), data,
                   shapes.managed)


@dataclass
class Link:
    id: UUID
    download: bool = False


@query("storage.place.link", permission=FILES, audiences=MANAGE)
def link(ctx: Context, data: Link) -> dict[str, Any]:
    """A link to any file stored here, working for a few minutes."""
    return files.link(ctx, files.get(ctx, data.id), download=data.download)


@dataclass
class One:
    id: UUID


@command("storage.place.delete", permission=FILES, audiences=MANAGE)
def delete(ctx: Context, data: One) -> dict[str, Any]:
    """Delete any file stored here."""
    return shapes.managed(files.delete(ctx, files.get(ctx, data.id)))


@command("storage.file.purge", permission="storage.file.purge", internal=True)
def purge(ctx: Context, data: One) -> dict[str, bool]:
    """Remove a deleted file's bytes."""
    return {"purged": files.purge(ctx, data.id)}


@command("storage.file.forget", permission="storage.file.forget", internal=True)
def forget(ctx: Context, data: One) -> dict[str, bool]:
    """Remove an upload nobody finished."""
    return {"forgotten": files.forget(ctx, data.id)}


OPERATIONS = [listing, link, delete, purge, forget]
INTERNAL = ["storage.file.purge", "storage.file.forget"]
