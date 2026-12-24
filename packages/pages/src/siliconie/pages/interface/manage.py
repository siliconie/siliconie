"""A place's website for its staff (``manage``): write pages as drafts, see their history, publish."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query
from siliconie.versions.interface import api as versions

from ..application import site
from ..application.ports import refusals
from ..domain import entities as e

MANAGE = ["manage"]
READ, WRITE, PUBLISH = "pages.read", "pages.write", "pages.publish"
PERMISSIONS = [READ, WRITE, PUBLISH]


def shown(ctx: Context, s: e.Site) -> dict[str, Any]:
    items = site._draft_items(ctx, s)
    where = site.paths(items)
    head = versions.tree(ctx, s.repository_id)["revision"]
    return {"id": s.id, "title": s.title, "tagline": s.tagline, "status": s.status, "home": s.home_id,
            "revision": head["id"] if head else None, "published_revision": s.published_revision,
            "published_at": s.published_at,
            "unpublished_changes": bool(head) and head["id"] != s.published_revision,
            "pages": [{"id": i, "type": x["type"], "title": x["title"], "parent": x["parent"], "depth": x["depth"],
                       "path": where.get(i, ""), "menu": bool(x["fields"].get("menu")),
                       "url": x["fields"].get("url", "")} for i, x in items.items()]}


@dataclass
class Nothing:
    pass


@query("pages.site.show", permission=READ, audiences=MANAGE)
def site_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The site: its pages and links as a tree, and whether the draft has changes not yet published."""
    with refusals():
        return shown(ctx, site.get(ctx))


@dataclass
class Create:
    title: str
    tagline: str = ""


@command("pages.site.create", permission=WRITE, audiences=MANAGE)
def site_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Start the place's website. It shows nothing until it is published."""
    with refusals():
        return shown(ctx, site.create(ctx, data.title, data.tagline))


@dataclass
class Update:
    title: str | None = None
    tagline: str | None = None
    home: UUID | None = None  # the page at the site's root


@command("pages.site.update", permission=WRITE, audiences=MANAGE)
def site_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change the site's title or tagline, or choose its home page."""
    with refusals():
        return shown(ctx, site.update(ctx, {k: v for k, v in vars(data).items() if v is not None}))


@dataclass
class One:
    id: UUID


@query("pages.page.show", permission=READ, audiences=MANAGE)
def page_show(ctx: Context, data: One) -> dict[str, Any]:
    """A page or link as the draft has it, with its body and fields."""
    with refusals():
        s = site.get(ctx)
        found = versions.items(ctx, s.repository_id, [data.id])
    item = found[0]
    return {"id": item["id"], "type": item["type"], "parent": item["parent"], **item["content"]}


@dataclass
class Add:
    title: str
    type: str = e.PAGE  # page, or link (a menu link to elsewhere)
    slug: str = ""  # its part of the address, such as "about"
    body: str = ""  # Markdown
    summary: str = ""
    image: str = ""  # a picture from the media library, by its id
    menu: bool = False
    url: str = ""  # a link's address
    parent: UUID | None = None
    after: UUID | None = None
    seen: UUID | None = None  # the revision you were looking at
    message: str = ""


@command("pages.page.add", permission=WRITE, audiences=MANAGE)
def page_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Add a page (or a menu link) to the draft. Pages sit under each other; addresses follow."""
    given = {k: v for k, v in vars(data).items() if v not in (None, "")}
    if data.type == e.PAGE:
        given["menu"] = data.menu
    with refusals():
        return site.add(ctx, given)


@dataclass
class Change:
    id: UUID
    title: str | None = None
    slug: str | None = None
    body: str | None = None
    summary: str | None = None
    image: str | None = None
    menu: bool | None = None
    url: str | None = None
    parent: UUID | None = None
    top: bool = False  # move it to the top
    after: UUID | None = None
    seen: UUID | None = None
    message: str = ""


@command("pages.page.update", permission=WRITE, audiences=MANAGE)
def page_update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a page in the draft, or move it. Pass ``seen``: if someone saved since, yours is refused rather than
    written over theirs."""
    given = {k: v for k, v in vars(data).items() if k not in ("id", "top", "parent") and v is not None}
    if data.parent is not None or data.top:
        given["parent"] = None if data.top else data.parent
    with refusals():
        return site.change(ctx, data.id, given)


@dataclass
class Remove:
    id: UUID
    seen: UUID | None = None


@command("pages.page.remove", permission=WRITE, audiences=MANAGE)
def page_remove(ctx: Context, data: Remove) -> dict[str, Any]:
    """Remove a page, with the pages under it, from the draft. The history keeps them."""
    with refusals():
        return site.remove(ctx, data.id, seen=data.seen)


@dataclass
class History:
    item: UUID | None = None  # one page's history
    after: UUID | None = None
    limit: int = 50


@query("pages.site.history", permission=READ, audiences=MANAGE)
def site_history(ctx: Context, data: History) -> dict[str, Any]:
    """Every save, newest first, of the site or of one page."""
    with refusals():
        s = site.get(ctx)
    return {"items": versions.history(ctx, s.repository_id, item=data.item, after=data.after,
                                      limit=max(1, min(data.limit, 200))), "published_revision": s.published_revision}


@dataclass
class Compare:
    old: UUID | None = None  # the published revision if not said
    new: UUID | None = None  # the draft if not said


@query("pages.site.compare", permission=READ, audiences=MANAGE)
def site_compare(ctx: Context, data: Compare) -> dict[str, Any]:
    """What changed between two revisions: by default, what publishing now would change."""
    with refusals():
        s = site.get(ctx)
        new = data.new or versions.tree(ctx, s.repository_id)["revision"]["id"]
        old = data.old or s.published_revision or new
        return versions.compare(ctx, s.repository_id, old, new)


@dataclass
class Restore:
    revision: UUID


@command("pages.site.restore", permission=WRITE, audiences=MANAGE)
def site_restore(ctx: Context, data: Restore) -> dict[str, Any]:
    """Make the draft what it was at an earlier revision. Nothing in between is lost."""
    with refusals():
        site.restore(ctx, data.revision)
        return shown(ctx, site.get(ctx))


@command("pages.site.publish", permission=PUBLISH, audiences=MANAGE)
def site_publish(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Show the draft as it is now to everyone. It needs a home page, and every page an address."""
    with refusals():
        return shown(ctx, site.publish(ctx))


@command("pages.site.offline", permission=PUBLISH, audiences=MANAGE)
def site_offline(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Stop showing the site."""
    with refusals():
        return shown(ctx, site.take_offline(ctx))


@command("pages.site.online", permission=PUBLISH, audiences=MANAGE)
def site_online(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Show the site again, as it was last published."""
    with refusals():
        return shown(ctx, site.bring_back(ctx))


OPERATIONS = [site_show, site_create, site_update, page_show, page_add, page_update, page_remove, site_history,
              site_compare, site_restore, site_publish, site_offline, site_online]
