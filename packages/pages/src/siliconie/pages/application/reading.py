"""What the public sees of a live site: its published revision only."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain.errors import Refused
from . import site
from .ports import pictures, store


def live(ctx: Context) -> e.Site:
    s = store().sites.of(ctx.container.id)
    if s is None or s.status != e.LIVE or s.published_revision is None:
        raise Refused("no_such_site")
    return s


def menu(ctx: Context, s: e.Site, items: dict[UUID, dict[str, Any]]) -> list[dict[str, Any]]:
    where = site.paths(items)
    out = []
    for i, x in items.items():
        if x["parent"] is not None:
            continue
        if x["type"] == e.LINK:
            out.append({"title": x["title"], "url": x["fields"].get("url", "")})
        elif x["fields"].get("menu"):
            out.append({"title": x["title"], "path": "" if i == s.home_id else where[i]})
    return out


def front(ctx: Context) -> dict[str, Any]:
    s = live(ctx)
    items = site._draft_items(ctx, s, s.published_revision)
    return {"title": s.title, "tagline": s.tagline, "menu": menu(ctx, s, items), "published_at": s.published_at}


def page(ctx: Context, path: str) -> dict[str, Any]:
    from siliconie.versions.interface import api as versions

    s = live(ctx)
    items = site._draft_items(ctx, s, s.published_revision)
    where = site.paths(items)
    wanted = path.strip("/")
    found = s.home_id if not wanted else next((i for i, p in where.items() if p == wanted), None)
    if found is None or found not in items:
        raise Refused("no_such_page")
    shown = versions.items(ctx, s.repository_id, [found], s.published_revision)[0]["content"]
    x = items[found]
    picture = None
    if x["fields"].get("image") and pictures() is not None:
        picture = pictures().link(ctx, str(x["fields"]["image"]))
    return {"title": shown["title"], "body": shown["body"], "summary": x["fields"].get("summary", ""),
            "picture": picture, "path": "" if found == s.home_id else where[found],
            "children": [{"title": items[i]["title"], "path": where[i],
                          "summary": items[i]["fields"].get("summary", "")}
                         for i, y in items.items() if y["parent"] == found and y["type"] == e.PAGE],
            "site": {"title": s.title, "tagline": s.tagline, "menu": menu(ctx, s, items)}}
