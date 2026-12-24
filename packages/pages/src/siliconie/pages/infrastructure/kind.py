"""A site is a kind of versions repository: pages (with a path segment, a summary, a picture, whether the menu
shows them) under each other, and links in the menu to elsewhere."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import plugin
from siliconie.versions.interface.api import TEXT, YES_NO, Field, ItemType, Kind, Rejected

from ..domain import entities as e


@plugin("pages_site", default=True)
class SiteKind(Kind):
    type = e.KIND
    label = _("Website")
    managed = True
    items = (
        ItemType(e.PAGE, _("Page"), under=("", e.PAGE), fields=(
            Field("slug", TEXT, _("Address"), required=True, most=80),
            Field("summary", TEXT, _("Summary"), most=300),
            Field("image", TEXT, _("Picture"), most=40),
            Field("menu", YES_NO, _("In the menu")),
        )),
        ItemType(e.LINK, _("Menu link"), under=("",), body=False, fields=(
            Field("url", TEXT, _("Address"), required=True, most=500),
        )),
    )

    def clean(self, item_type: str, title: str, body: str, fields: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
        if not title.strip():
            raise Rejected("title", "required")
        if item_type == e.PAGE and fields.get("slug") is not None:
            slug = str(fields["slug"]).strip().lower()
            if not e.SLUG.match(slug):
                raise Rejected("slug", "invalid_slug")
            fields = {**fields, "slug": slug}
        if item_type == e.LINK and fields.get("url") is not None:
            url = str(fields["url"]).strip()
            if not (url.startswith("https://") or url.startswith("/")):
                raise Rejected("url", "invalid_link_address")
            fields = {**fields, "url": url}
        return title, body, fields
