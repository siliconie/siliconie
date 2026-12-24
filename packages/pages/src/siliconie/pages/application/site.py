"""Writing a place's site: its pages are items of a versions repository, so every save is kept, can be compared and
restored. Publishing names the revision the public sees."""
from __future__ import annotations

from typing import Any
from uuid import UUID

import re

from siliconie.kernel import Context, Invalid, new_id
from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import Published
from .ports import as_uuid, now, pictures, store


def get(ctx: Context) -> e.Site:
    s = store().sites.of(ctx.container.id)
    if s is None:
        raise Refused("no_site_yet")
    return s


def create(ctx: Context, title: Any, tagline: Any = "") -> e.Site:
    if store().sites.of(ctx.container.id) is not None:
        raise Refused("site_exists")
    name = str(title or "").strip()
    if not name:
        raise Rejected("title", "required")
    if len(name) > 200:
        raise Rejected("title", "too_long")
    repo = versions.create(ctx, e.KIND, name, subject_type=e.KIND, subject_id=ctx.container.id)
    s = e.Site(id=new_id(), container_id=ctx.container.id, repository_id=repo["id"], title=name,
               tagline=str(tagline or "").strip()[:300], created_at=now())
    store().sites.add(s)
    ctx.changed("pages.site", resource=s.id)
    return s


def update(ctx: Context, given: dict[str, Any]) -> e.Site:
    s = get(ctx)
    if "title" in given:
        name = str(given["title"] or "").strip()
        if not name or len(name) > 200:
            raise Rejected("title", "required" if not name else "too_long")
        s.title = name
        versions.update(ctx, s.repository_id, title=name)
    if "tagline" in given:
        s.tagline = str(given["tagline"] or "").strip()[:300]
    if "home" in given:
        home = as_uuid(given["home"], "home")
        if home is not None and _draft_items(ctx, s).get(home, {}).get("type") != e.PAGE:
            raise Rejected("home", "no_such_page")
        s.home_id = home
    store().sites.save(s)
    ctx.changed("pages.site", resource=s.id)
    return s


def _save(ctx: Context, repository_id: UUID, changes: list[dict[str, Any]], **given: Any) -> dict[str, Any]:
    """Save through versions, naming a field as the page has it (``slug``), not as the change list does."""
    try:
        return versions.save(ctx, repository_id, changes, **given)
    except Invalid as exc:
        raise Invalid(fields={re.sub(r"^changes\.\d+\.(fields\.)?", "", k): v
                              for k, v in (exc.fields or {}).items()}) from None


# -- the draft ------------------------------------------------------------------------------------------------------
def _draft_items(ctx: Context, s: e.Site, at: Any = None) -> dict[UUID, dict[str, Any]]:
    """Every item with its type, parent and fields."""
    tree = versions.tree(ctx, s.repository_id, at)
    ids = [x["id"] for x in tree["items"]]
    found = {x["id"]: x for x in versions.items(ctx, s.repository_id, ids, at)} if ids else {}
    return {x["id"]: {**x, "fields": (found.get(x["id"], {}).get("content") or {}).get("fields") or {}}
            for x in tree["items"]}


def _fields(given: dict[str, Any], kind: str) -> dict[str, Any]:
    keys = ("slug", "summary", "image", "menu") if kind == e.PAGE else ("url",)
    return {k: given[k] for k in keys if k in given}


def add(ctx: Context, given: dict[str, Any]) -> dict[str, Any]:
    s = get(ctx)
    kind = given.get("type") or e.PAGE
    if kind not in (e.PAGE, e.LINK):
        raise Rejected("type", "invalid_item_type")
    items = _draft_items(ctx, s)
    if len(items) >= e.MOST_PAGES:
        raise Rejected("title", "too_many_pages")
    parent = as_uuid(given.get("parent"), "parent")
    _slug_free(items, given.get("slug"), parent, None)
    change = {"op": "add", "type": kind, "title": given.get("title") or "", "fields": _fields(given, kind),
              "parent": str(parent) if parent else None, "ref": "new"}
    if kind == e.PAGE:
        change["body"] = given.get("body") or ""
    if given.get("after"):
        change["after"] = str(given["after"])
    made = _save(ctx, s.repository_id, [change], seen=given.get("seen") or versions.ANY,
                         message=str(given.get("message") or ""))
    ctx.changed("pages.site", resource=s.id)
    return {"id": made["added"]["new"], "revision": made["revision"]}


def _slug_free(items: dict[UUID, dict[str, Any]], slug: Any, parent: UUID | None, item: UUID | None) -> None:
    if not slug:
        return
    for i, x in items.items():
        if i != item and x["parent"] == parent and x["fields"].get("slug") == slug:
            raise Rejected("slug", "slug_taken")


def change(ctx: Context, item_id: Any, given: dict[str, Any]) -> dict[str, Any]:
    s = get(ctx)
    item = as_uuid(item_id, "id")
    items = _draft_items(ctx, s)
    if item not in items:
        raise Refused("no_such_page")
    x = items[item]
    if "slug" in given:
        _slug_free(items, given["slug"], x["parent"], item)
    op: dict[str, Any] = {"op": "update", "item": str(item)}
    if "title" in given:
        op["title"] = given["title"]
    if "body" in given and x["type"] == e.PAGE:
        op["body"] = given["body"]
    fields = _fields(given, x["type"])
    if fields:
        op["fields"] = fields
    changes = [op] if len(op) > 2 else []
    if "parent" in given or "after" in given:
        parent = as_uuid(given.get("parent"), "parent") if "parent" in given else x["parent"]
        _slug_free(items, given.get("slug", x["fields"].get("slug")), parent, item)
        move = {"op": "move", "item": str(item), "parent": str(parent) if parent else None}
        if given.get("after"):
            move["after"] = str(given["after"])
        changes.append(move)
    if not changes:
        return {"id": item, "revision": versions.tree(ctx, s.repository_id)["revision"]}
    made = _save(ctx, s.repository_id, changes, seen=given.get("seen") or versions.ANY,
                         message=str(given.get("message") or ""))
    ctx.changed("pages.site", resource=s.id)
    return {"id": item, "revision": made["revision"]}


def remove(ctx: Context, item_id: Any, *, seen: Any = None) -> dict[str, Any]:
    s = get(ctx)
    item = as_uuid(item_id, "id")
    if item == s.home_id:
        raise Refused("page_is_home")
    if item not in _draft_items(ctx, s):
        raise Refused("no_such_page")
    made = _save(ctx, s.repository_id, [{"op": "remove", "item": str(item), "children": "remove"}],
                         seen=seen or versions.ANY)
    ctx.changed("pages.site", resource=s.id)
    return {"revision": made["revision"]}


def restore(ctx: Context, revision: Any) -> dict[str, Any]:
    s = get(ctx)
    made = versions.restore(ctx, s.repository_id, revision, message="Restored")
    ctx.changed("pages.site", resource=s.id)
    return made


# -- publishing -----------------------------------------------------------------------------------------------------
def paths(items: dict[UUID, dict[str, Any]]) -> dict[UUID, str]:
    """Each page's path from the site's root, such as ``about/team``."""
    out: dict[UUID, str] = {}

    def walk(i: UUID) -> str:
        if i not in out:
            x = items[i]
            up = walk(x["parent"]) + "/" if x["parent"] in items else ""
            out[i] = up + str(x["fields"].get("slug") or "")
        return out[i]

    for i, x in items.items():
        if x["type"] == e.PAGE:
            walk(i)
    return out


def publish(ctx: Context) -> e.Site:
    s = store().sites.locked_of(ctx.container.id)
    if s is None:
        raise Refused("no_site_yet")
    items = _draft_items(ctx, s)
    pages = [i for i, x in items.items() if x["type"] == e.PAGE]
    if not pages:
        raise Refused("no_pages")
    if s.home_id is None or s.home_id not in items:
        raise Refused("choose_a_home_page")
    missing = [i for i in pages if not items[i]["fields"].get("slug")]
    if missing:
        raise Refused("pages_need_slugs")
    head = versions.tree(ctx, s.repository_id)["revision"]
    s.published_revision, s.published_at, s.published_by, s.status = head["id"], now(), ctx.actor.id, e.LIVE
    store().sites.save(s)
    found = pictures()
    if found is not None:
        found.published(ctx, s.id, sorted({str(items[i]["fields"]["image"]) for i in pages
                                           if items[i]["fields"].get("image")}))
    ctx.emit(Published(site=s.id, container=s.container_id, revision=head["id"]))
    ctx.changed("pages.site", resource=s.id)
    return s


def take_offline(ctx: Context) -> e.Site:
    s = get(ctx)
    if s.status != e.LIVE:
        raise Refused("site_not_live")
    s.status = e.OFFLINE
    store().sites.save(s)
    ctx.changed("pages.site", resource=s.id)
    return s


def bring_back(ctx: Context) -> e.Site:
    s = get(ctx)
    if s.status != e.OFFLINE or s.published_revision is None:
        raise Refused("site_not_offline")
    s.status = e.LIVE
    store().sites.save(s)
    ctx.changed("pages.site", resource=s.id)
    return s
