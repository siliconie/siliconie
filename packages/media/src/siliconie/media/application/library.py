"""The media library: upload into it, organise it, find things, and hand out links. Other packages note where
they use an asset, so nothing in use is removed by mistake."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store

PURPOSE = "media.asset"
LIMITS = (50.0, ["image/*", "video/*", "audio/*", "application/pdf", "text/plain", "text/csv",
                 "application/vnd.openxmlformats-officedocument.*", "application/msword"])


# -- folders --------------------------------------------------------------------------------------------------------
def folder(ctx: Context, folder_id: Any) -> e.Folder | None:
    key = as_uuid(folder_id, "folder")
    if key is None:
        return None
    f = store().folders.get(key)
    if f is None or f.container_id != ctx.container.id:
        raise Rejected("folder", "no_such_folder")
    return f


def _depth(f: e.Folder | None) -> int:
    n = 0
    while f is not None and n <= e.MOST_DEPTH:
        n += 1
        f = store().folders.get(f.parent_id) if f.parent_id else None
    return n


def make_folder(ctx: Context, name: Any, parent: Any = None) -> e.Folder:
    up = folder(ctx, parent)
    if _depth(up) >= e.MOST_DEPTH:
        raise Rejected("parent", "too_deep")
    have = store().folders.of(ctx.container.id)
    if len(have) >= e.MOST_FOLDERS:
        raise Rejected("name", "too_many_folders")
    f = e.Folder(id=new_id(), container_id=ctx.container.id, name=rules.text(name, "name", 100, needed=True),
                 parent_id=up.id if up else None, created_at=now())
    if any(x.name.lower() == f.name.lower() and x.parent_id == f.parent_id for x in have):
        raise Rejected("name", "folder_exists")
    store().folders.add(f)
    ctx.changed("media.folder", resource=f.id)
    return f


def change_folder(ctx: Context, folder_id: Any, given: dict[str, Any]) -> e.Folder:
    f = folder(ctx, folder_id)
    if f is None:
        raise Refused("no_such_folder")
    if "name" in given:
        f.name = rules.text(given["name"], "name", 100, needed=True)
    if "parent" in given:
        up = folder(ctx, given["parent"])
        cur = up
        while cur is not None:  # not into itself or below itself
            if cur.id == f.id:
                raise Rejected("parent", "folder_loop")
            cur = store().folders.get(cur.parent_id) if cur.parent_id else None
        if _depth(up) >= e.MOST_DEPTH:
            raise Rejected("parent", "too_deep")
        f.parent_id = up.id if up else None
    store().folders.save(f)
    ctx.changed("media.folder", resource=f.id)
    return f


def remove_folder(ctx: Context, folder_id: Any) -> None:
    f = folder(ctx, folder_id)
    if f is None:
        raise Refused("no_such_folder")
    if store().folders.has_anything(f.id):
        raise Refused("folder_not_empty")
    store().folders.remove(f.id)
    ctx.changed("media.folder", resource=f.id)


# -- assets ---------------------------------------------------------------------------------------------------------
def get(ctx: Context, asset_id: Any) -> e.Asset:
    a = store().assets.get(as_uuid(asset_id, "id"))
    if a is None or a.container_id != ctx.container.id:
        raise Refused("no_such_asset")
    return a


def upload(ctx: Context, name: Any, content_type: Any, size: Any) -> tuple[dict, dict]:
    """Start an upload into the library; ``add`` it once its bytes are in."""
    return storage.start(ctx, rules.text(name, "name", 200, needed=True), str(content_type or ""), int(size or 0),
                         purpose=PURPOSE, person=ctx.actor.id, default=LIMITS)


def limits(ctx: Context) -> dict[str, Any]:
    return storage.limits(ctx, PURPOSE, LIMITS)


def add(ctx: Context, file_id: Any, given: dict[str, Any]) -> e.Asset:
    key = as_uuid(file_id, "file")
    f = storage.file(ctx, key) if key else None
    if f is None or f.get("purpose") != PURPOSE:
        raise Rejected("file", "no_such_file")
    if f.get("status") != "ready":
        raise Rejected("file", "file_not_ready")
    if store().assets.by_file(ctx.container.id, key) is not None:
        raise Refused("asset_exists")
    at = now()
    content_type = str(f.get("content_type") or "")
    a = e.Asset(id=new_id(), container_id=ctx.container.id, file_id=key, name=str(f.get("name") or "")[:200],
                kind=e.kind_of(content_type), content_type=content_type, size=int(f.get("size") or 0),
                uploaded_by=ctx.actor.id, created_at=at, updated_at=at)
    _apply(ctx, a, given)
    store().assets.add(a)
    ctx.changed("media.asset", resource=a.id)
    return a


def _apply(ctx: Context, a: e.Asset, given: dict[str, Any]) -> None:
    if given.get("name"):
        a.name = rules.text(given["name"], "name", 200, needed=True)
    for k, most in (("alt", 500), ("caption", 1000), ("credit", 200)):
        if k in given and given[k] is not None:
            setattr(a, k, rules.text(given[k], k, most))
    if "folder" in given:
        f = folder(ctx, given["folder"])
        a.folder_id = f.id if f else None
    if given.get("tags") is not None:
        a.tags = rules.tags(given["tags"])


def update(ctx: Context, asset_id: Any, given: dict[str, Any]) -> e.Asset:
    a = get(ctx, asset_id)
    _apply(ctx, a, given)
    a.updated_at = now()
    store().assets.save(a)
    ctx.changed("media.asset", resource=a.id)
    return a


def remove(ctx: Context, asset_id: Any, *, even_if_used: bool = False) -> None:
    a = get(ctx, asset_id)
    if store().uses.of(a.id) and not even_if_used:
        raise Refused("asset_in_use")
    store().assets.remove(a.id)
    try:
        storage.delete(ctx, a.file_id)
    except Exception:  # noqa: BLE001 - the record is gone; the bytes are storage's to clean up
        pass
    ctx.changed("media.asset", resource=a.id)


def link(ctx: Context, a: e.Asset, *, download: bool = False) -> dict[str, Any]:
    return storage.link(ctx, a.file_id, download=download)


# -- uses -----------------------------------------------------------------------------------------------------------
def use(ctx: Context, asset_id: UUID, kind: str, thing: UUID, label: str = "") -> e.Asset:
    a = get(ctx, asset_id)
    if store().uses.find(a.id, kind, thing) is None:
        store().uses.add(e.Use(id=new_id(), asset_id=a.id, kind=kind[:60], thing=thing, label=label[:200]))
    return a


def unuse(ctx: Context, kind: str, thing: UUID, asset_id: UUID | None = None) -> int:
    return store().uses.drop(kind, thing, asset_id)
