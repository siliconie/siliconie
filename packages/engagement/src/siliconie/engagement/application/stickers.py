"""Sticker packs. The platform's packs, kept at the root, are everyone's; a place's packs are for what happens in it
and in the places inside it. A sticker's picture is a file in storage, kept for ``engagement.sticker`` in the pack's
place."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from .ports import now, refusals, store

PURPOSE = "engagement.sticker"
NAME_MAX = 60
STICKERS_MAX = 200
SIZE_MAX = 512 * 1024


def create_pack(ctx: Context, code: Any, name: Any) -> e.StickerPack:
    with refusals():
        c = rules.code(code)
        n = rules.text(name, "name", 100, required=True)
    s = store()
    place = ctx.container.id
    if s.packs.by_code(place, c) is not None:
        raise Conflict(code="pack_code_taken")
    packs = s.packs.of_places([place], archived=True)
    pack = e.StickerPack(id=new_id(), container_id=place, code=c, name=n, position=len(packs),
                         created_by=ctx.actor.id, created_at=now())
    s.packs.add(pack)
    ctx.changed("pack")
    return pack


def pack_here(ctx: Context, pack_id: UUID) -> e.StickerPack:
    found = store().packs.get(pack_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="pack_not_found")
    return found


def update_pack(ctx: Context, pack_id: UUID, name: Any = None, status: Any = None,
                position: Any = None) -> e.StickerPack:
    pack = pack_here(ctx, pack_id)
    if name is not None:
        with refusals():
            pack.name = rules.text(name, "name", 100, required=True)
    if status is not None:
        if status not in (e.ACTIVE, e.ARCHIVED):
            raise Invalid(fields={"status": "invalid"})
        pack.status = status
    if position is not None:
        if isinstance(position, bool) or not isinstance(position, int) or position < 0:
            raise Invalid(fields={"position": "invalid"})
        pack.position = position
    store().packs.save(pack)
    ctx.changed("pack")
    return pack


def upload(ctx: Context, pack_id: UUID, name: str, content_type: str, size: int) -> tuple[dict, dict]:
    """Start the upload of a sticker's picture: a still or moving image of at most half a megabyte."""
    pack_here(ctx, pack_id)
    if not isinstance(content_type, str) or not content_type.startswith("image/"):
        raise Invalid(fields={"content_type": "not_an_image"})
    if isinstance(size, bool) or not isinstance(size, int) or size > SIZE_MAX:
        raise Invalid(fields={"size": "too_large"})
    return storage.start(ctx, name, content_type, size, purpose=PURPOSE, person=ctx.actor.id)


def add(ctx: Context, pack_id: UUID, file_id: UUID, name: Any, emoji: Any = "") -> e.Sticker:
    """Add an uploaded picture to a pack."""
    pack = pack_here(ctx, pack_id)
    with refusals():
        n = rules.text(name, "name", NAME_MAX, required=True)
        em = rules.text(emoji, "emoji", e.EMOJI_MAX)
    f = storage.file(ctx, file_id)
    if f is None or f["purpose"] != PURPOSE:
        raise Invalid(fields={"file": "not_found"})
    if f["status"] != "ready":
        raise Invalid(fields={"file": "not_ready"})
    s = store()
    there = s.stickers.of_packs([pack.id])
    if len(there) >= STICKERS_MAX:
        raise Conflict(code="pack_full")
    if any(x.file_id == f["id"] for x in there):
        raise Conflict(code="sticker_exists")
    item = e.Sticker(id=new_id(), pack_id=pack.id, container_id=pack.container_id, name=n, file_id=f["id"],
                     emoji=em, position=len(there), created_at=now())
    s.stickers.add(item)
    ctx.changed("sticker")
    return item


def remove(ctx: Context, sticker_id: UUID) -> None:
    """Take a sticker out of its pack. Reactions made with it stay counted, and show as a sticker that is gone."""
    s = store()
    found = s.stickers.get(sticker_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="sticker_not_found")
    s.stickers.delete([found.id])
    try:
        storage.delete(ctx, found.file_id)
    except NotFound:
        pass
    ctx.changed("sticker")


def of_place(ctx: Context) -> list[tuple[e.StickerPack, list[e.Sticker]]]:
    """The place's own packs, archived ones too, for its managers."""
    s = store()
    packs = s.packs.of_places([ctx.container.id], archived=True)
    return with_stickers(packs)


def with_stickers(packs: list[e.StickerPack]) -> list[tuple[e.StickerPack, list[e.Sticker]]]:
    by_pack: dict[UUID, list[e.Sticker]] = {p.id: [] for p in packs}
    for st in store().stickers.of_packs(list(by_pack)):
        by_pack[st.pack_id].append(st)
    return [(p, sorted(by_pack[p.id], key=lambda x: x.position)) for p in packs]


def places_for(place: UUID | None) -> list[UUID]:
    """Whose packs may be used in a place: the platform's, the place's own, and those of the places it is in."""
    root = containers.root()
    out = [root.id] if root is not None else []
    if place is not None:
        out += [c.id for c in containers.ancestors(place)] + [place]
    return list(dict.fromkeys(out))


def available(ctx: Context, place: UUID | None) -> list[tuple[e.StickerPack, list[e.Sticker]]]:
    """The active packs that may be used in a place, or only the platform's."""
    packs = store().packs.of_places(places_for(place))
    return with_stickers(packs)


def usable(ctx: Context, sticker_id: str, place: UUID) -> bool:
    try:
        sid = UUID(str(sticker_id))
    except ValueError:
        return False
    s = store()
    found = s.stickers.get(sid)
    if found is None:
        return False
    pack = s.packs.get(found.pack_id)
    return pack is not None and pack.status == e.ACTIVE and pack.container_id in places_for(place)


def links(stickers: list[e.Sticker]) -> dict[UUID, str]:
    """Short-lived links to stickers' pictures, made in each sticker's place."""
    out: dict[UUID, str] = {}
    by_place: dict[UUID, list[e.Sticker]] = {}
    for st in stickers:
        by_place.setdefault(st.container_id, []).append(st)
    for place, items in by_place.items():
        with system_context(place) as there:
            for st in items:
                try:
                    out[st.id] = storage.link(there, st.file_id)["url"]
                except Exception:  # a picture that is gone shows as missing, not as a failure
                    continue
    return out


def find(ids: list[UUID]) -> list[e.Sticker]:
    s = store()
    return [st for st in (s.stickers.get(i) for i in ids) if st is not None]
