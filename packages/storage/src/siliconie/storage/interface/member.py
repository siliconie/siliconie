"""A person's own files (the ``member`` audience): upload one, fetch a link to it, list and delete the ones you
uploaded here."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, NotFound, Page, command, page_of, query

from ..application import files
from . import shapes

MEMBER = ["member"]
OWN = "storage.own"
PERMISSIONS = [OWN]


def me(ctx: Context) -> UUID:
    if not ctx.actor.is_a("person"):
        raise Forbidden(code="person_required")
    return ctx.actor.id


def mine(ctx: Context, file_id: UUID):
    f = files.get(ctx, file_id)
    if f.created_by != me(ctx):
        raise NotFound(code="file_not_found")
    return f


@dataclass
class Start:
    name: str
    size: int  # in bytes
    content_type: str = ""


@command("storage.file.upload", permission=OWN, audiences=MEMBER)
def upload(ctx: Context, data: Start) -> dict[str, Any]:
    """Start uploading a file here. Send its bytes to ``upload.url`` with ``upload.method`` and
    ``upload.headers``; then, when ``upload.direct``, call storage.file.finish."""
    f, target = files.start(ctx, data.name, data.content_type, data.size, person=me(ctx))
    return {"file": shapes.file(f), "upload": target}


@dataclass
class One:
    id: UUID


@command("storage.file.finish", permission=OWN, audiences=MEMBER)
def finish(ctx: Context, data: One) -> dict[str, Any]:
    """Finish an upload whose bytes went straight to the provider."""
    mine(ctx, data.id)
    return shapes.file(files.finish(ctx, data.id))


@query("storage.file.show", permission=OWN, audiences=MEMBER)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """A file you uploaded here."""
    return shapes.file(mine(ctx, data.id))


@dataclass
class Link:
    id: UUID
    download: bool = False  # save it rather than open it in the browser


@query("storage.file.link", permission=OWN, audiences=MEMBER)
def link(ctx: Context, data: Link) -> dict[str, Any]:
    """A link to a file you uploaded, working for a few minutes."""
    return files.link(ctx, mine(ctx, data.id), download=data.download)


@query("storage.file.list", permission=OWN, audiences=MEMBER)
def listing(ctx: Context, data: Page) -> dict[str, Any]:
    """The files you uploaded here, newest first."""
    person = me(ctx)
    return page_of(ctx, lambda before, limit: files.page(ctx, before, limit, created_by=person), data, shapes.file)


@command("storage.file.delete", permission=OWN, audiences=MEMBER)
def delete(ctx: Context, data: One) -> dict[str, Any]:
    """Delete a file you uploaded here."""
    return shapes.file(files.delete(ctx, mine(ctx, data.id)))


OPERATIONS = [upload, finish, show, link, listing, delete]
