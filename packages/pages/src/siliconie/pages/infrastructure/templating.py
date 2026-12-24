"""A website as a template, where templates is installed: share a site's draft (pages, links, home page; not its
pictures, which belong to the place), and start a new place's site from one."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import plugin
from siliconie.templates.interface.kinds import Kind, Refused, Rejected
from siliconie.versions.interface import api as versions

from ..application import site
from ..domain import entities as e
from ..domain.errors import Refused as PagesRefused

KEYS = {e.PAGE: ("slug", "summary", "menu"), e.LINK: ("url",)}


@plugin("pages", default=True)
class SiteTemplates(Kind):
    key = e.KIND
    label = _("Website")
    permission = "pages.write"

    def check(self, payload: dict[str, Any]) -> dict[str, Any]:
        items = payload.get("items")
        if not isinstance(items, list) or not items or len(items) > e.MOST_PAGES:
            raise Rejected("payload", "invalid_site_template")
        out = []
        for i, x in enumerate(items):
            if not isinstance(x, dict) or x.get("type") not in KEYS:
                raise Rejected("payload", "invalid_site_template")
            parent = x.get("parent")
            if parent is not None and (not isinstance(parent, int) or not 0 <= parent < i):
                raise Rejected("payload", "invalid_site_template")
            fields = {k: x["fields"][k] for k in KEYS[x["type"]] if k in (x.get("fields") or {})}
            out.append({"type": x["type"], "title": str(x.get("title") or "")[:200],
                        "body": str(x.get("body") or "")[:100_000], "fields": fields, "parent": parent})
        home = payload.get("home")
        if not isinstance(home, int) or not 0 <= home < len(out) or out[home]["type"] != e.PAGE:
            home = None
        return {"title": str(payload.get("title") or "")[:200], "tagline": str(payload.get("tagline") or "")[:300],
                "home": home, "items": out}

    def capture(self, ctx: Any, thing_id: str) -> dict[str, Any]:
        try:
            s = site.get(ctx)
        except PagesRefused:
            raise Refused("unknown_template") from None
        if str(s.id) != str(thing_id):
            raise Refused("unknown_template")
        items = site._draft_items(ctx, s)
        order = list(items)
        bodies = {x["id"]: x["content"].get("body") or "" for x in versions.items(ctx, s.repository_id, order)}
        place = {k: n for n, k in enumerate(order)}
        return {"title": s.title, "tagline": s.tagline, "home": place.get(s.home_id),
                "items": [{"type": items[k]["type"], "title": items[k]["title"], "body": bodies.get(k, ""),
                           "fields": {f: v for f, v in items[k]["fields"].items() if f != "image"},
                           "parent": place.get(items[k]["parent"])} for k in order]}

    def make(self, ctx: Any, payload: dict[str, Any], name: str) -> dict[str, Any]:
        try:
            s = site.create(ctx, name or payload["title"] or "Website", payload.get("tagline", ""))
        except PagesRefused as exc:
            raise Refused(exc.code) from None
        made: list[Any] = []
        for x in payload["items"]:
            given = {"type": x["type"], "title": x["title"], **x["fields"]}
            if x["type"] == e.PAGE:
                given["body"] = x["body"]
            if x["parent"] is not None:
                given["parent"] = made[x["parent"]]
            made.append(site.add(ctx, given)["id"])
        if payload.get("home") is not None:
            site.update(ctx, {"home": made[payload["home"]]})
        return {"id": str(s.id), "label": s.title}


PLUGINS = [SiteTemplates]
LISTENERS: list[Any] = []
