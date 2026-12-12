"""Sticker packs, for the people who look after them: a place's owners in the place (``manage``), and the platform's
staff for the packs everyone may use (``platform``, kept at the root)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import stickers
from . import shapes

AUDIENCES = ["manage", "platform"]
STICKERS = "engagement.stickers"
PERMISSIONS = [STICKERS]


@dataclass
class Nothing:
    pass


@query("engagement.pack.list", permission=STICKERS, audiences=AUDIENCES)
def packs(ctx: Context, data: Nothing) -> dict[str, Any]:
    """This place's packs, archived ones too, with their stickers."""
    return {"packs": shapes.packs(stickers.of_place(ctx))}


@dataclass
class NewPack:
    code: str
    name: str


@command("engagement.pack.create", permission=STICKERS, audiences=AUDIENCES)
def create(ctx: Context, data: NewPack) -> dict[str, Any]:
    return shapes.pack(stickers.create_pack(ctx, data.code, data.name), [], {})


@dataclass
class PackChange:
    id: UUID
    name: str | None = None
    status: str | None = None  # active or archived; an archived pack cannot be used
    position: int | None = None


@command("engagement.pack.update", permission=STICKERS, audiences=AUDIENCES)
def update(ctx: Context, data: PackChange) -> dict[str, Any]:
    pack = stickers.update_pack(ctx, data.id, data.name, data.status, data.position)
    return shapes.packs(stickers.with_stickers([pack]))[0]


@dataclass
class Upload:
    pack: UUID
    name: str
    content_type: str
    size: int


@command("engagement.sticker.upload", permission=STICKERS, audiences=AUDIENCES)
def upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a sticker's picture (an image of at most half a megabyte, unless the place sets its own limit
    for ``engagement.sticker``). Send its bytes as ``upload`` says, finish a direct upload with
    ``storage.file.finish``, then add it with ``engagement.sticker.add``."""
    f, target = stickers.upload(ctx, data.pack, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@dataclass
class NewSticker:
    pack: UUID
    file: UUID
    name: str
    emoji: str = ""


@command("engagement.sticker.add", permission=STICKERS, audiences=AUDIENCES)
def add(ctx: Context, data: NewSticker) -> dict[str, Any]:
    item = stickers.add(ctx, data.pack, data.file, data.name, data.emoji)
    return shapes.sticker(item, stickers.links([item]))


@dataclass
class StickerId:
    id: UUID


@command("engagement.sticker.remove", permission=STICKERS, audiences=AUDIENCES)
def remove(ctx: Context, data: StickerId) -> dict[str, Any]:
    stickers.remove(ctx, data.id)
    return {"removed": True}


OPERATIONS = [packs, create, update, upload, add, remove]
