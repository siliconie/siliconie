"""The media library for a place's staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import library
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE = "media.read", "media.manage"
PERMISSIONS = [READ, WRITE]


@dataclass
class Listing(Page):
    folder: UUID | None = None
    top: bool = False  # only what sits in no folder
    kind: str = ""  # image, video, audio, document or other
    tag: str = ""
    words: str = ""  # in the name, alt text or caption
    unused: bool = False  # only what nothing uses


@query("media.asset.list", permission=READ, audiences=MANAGE)
def asset_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The library, newest first, with a short-lived link to each."""
    with refusals():
        if data.kind and data.kind not in e.KINDS:
            raise Rejected("kind", "invalid_media_kind")
        f = library.folder(ctx, data.folder)
    return page_of(ctx, lambda after, limit: store().assets.page(
        ctx.container.id, after, limit, folder=f.id if f else None, top=data.top, kind=data.kind,
        tag=data.tag.strip().lower(), words=data.words.strip(), unused=data.unused), data,
        lambda a: shapes.asset(ctx, a))


@dataclass
class One:
    id: UUID


@query("media.asset.show", permission=READ, audiences=MANAGE)
def asset_show(ctx: Context, data: One) -> dict[str, Any]:
    """An asset, with who uploaded it and where it is used."""
    with refusals():
        return shapes.asset(ctx, library.get(ctx, data.id), full=True)


@query("media.asset.limits", permission=WRITE, audiences=MANAGE)
def asset_limits(ctx: Context, data: Page) -> dict[str, Any]:
    """What an upload may be here: its largest size and the kinds of file taken."""
    return library.limits(ctx)


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@command("media.asset.upload", permission=WRITE, audiences=MANAGE)
def asset_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start an upload: answers the file and where to send its bytes. Then ``media.asset.add`` it."""
    with refusals():
        f, target = library.upload(ctx, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@dataclass
class Add:
    file: UUID
    name: str = ""
    alt: str = ""
    caption: str = ""
    credit: str = ""
    folder: UUID | None = None
    tags: list[str] = field(default_factory=list)


@command("media.asset.add", permission=WRITE, audiences=MANAGE)
def asset_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Put an uploaded file in the library."""
    with refusals():
        return shapes.asset(ctx, library.add(ctx, data.file, vars(data)), full=True)


@dataclass
class Update:
    id: UUID
    name: str | None = None
    alt: str | None = None
    caption: str | None = None
    credit: str | None = None
    folder: UUID | None = None
    top: bool = False  # take it out of its folder
    tags: list[str] | None = None


@command("media.asset.update", permission=WRITE, audiences=MANAGE)
def asset_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Rename an asset, describe it, tag it or move it to a folder."""
    given = {k: v for k, v in vars(data).items() if k not in ("id", "top") and v is not None}
    if data.top:
        given["folder"] = None
    with refusals():
        return shapes.asset(ctx, library.update(ctx, data.id, given), full=True)


@dataclass
class Remove:
    id: UUID
    even_if_used: bool = False  # remove it although something shows it


@command("media.asset.remove", permission=WRITE, audiences=MANAGE)
def asset_remove(ctx: Context, data: Remove) -> dict[str, Any]:
    """Remove an asset and its file. One in use stays, unless you say so."""
    with refusals():
        library.remove(ctx, data.id, even_if_used=data.even_if_used)
    return {"removed": True}


@query("media.folder.list", permission=READ, audiences=MANAGE)
def folder_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Every folder here, by name; ``parent`` says where each sits."""
    return {"items": [shapes.folder(f) for f in store().folders.of(ctx.container.id)]}


@dataclass
class NewFolder:
    name: str
    parent: UUID | None = None


@command("media.folder.create", permission=WRITE, audiences=MANAGE)
def folder_create(ctx: Context, data: NewFolder) -> dict[str, Any]:
    """Make a folder, perhaps inside another (five deep at most)."""
    with refusals():
        return shapes.folder(library.make_folder(ctx, data.name, data.parent))


@dataclass
class ChangeFolder:
    id: UUID
    name: str | None = None
    parent: UUID | None = None
    top: bool = False  # move it to the top


@command("media.folder.update", permission=WRITE, audiences=MANAGE)
def folder_update(ctx: Context, data: ChangeFolder) -> dict[str, Any]:
    """Rename a folder or move it."""
    given: dict[str, Any] = {}
    if data.name is not None:
        given["name"] = data.name
    if data.parent is not None or data.top:
        given["parent"] = None if data.top else data.parent
    with refusals():
        return shapes.folder(library.change_folder(ctx, data.id, given))


@command("media.folder.remove", permission=WRITE, audiences=MANAGE)
def folder_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Remove an empty folder."""
    with refusals():
        library.remove_folder(ctx, data.id)
    return {"removed": True}


OPERATIONS = [asset_list, asset_show, asset_limits, asset_upload, asset_add, asset_update, asset_remove, folder_list,
              folder_create, folder_update, folder_remove]
