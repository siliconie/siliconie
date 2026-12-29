"""The template gallery (``member``): published templates shared with everyone, and this place's own."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, page_of, query

from ..application import library
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
BROWSE = "templates.browse"
PERMISSIONS = [BROWSE]


@dataclass
class Gallery(Page):
    kind: str = ""
    tag: str = ""
    words: str = ""  # in the name or summary


@query("templates.gallery.list", permission=BROWSE, audiences=MEMBER)
def gallery_list(ctx: Context, data: Gallery) -> dict[str, Any]:
    """Templates on offer, newest first."""
    return page_of(ctx, lambda after, limit: store().templates.page(
        after, limit, shared_with=ctx.container.id, statuses=[e.PUBLISHED], hidden=False,
        kinds=[data.kind] if data.kind else [],
        tag=data.tag.strip().lower(), words=data.words.strip()), data, shapes.brief)


@dataclass
class One:
    id: UUID


@query("templates.gallery.show", permission=BROWSE, audiences=MEMBER)
def gallery_show(ctx: Context, data: One) -> dict[str, Any]:
    """A template on offer: what it makes and its versions."""
    with refusals():
        return shapes.template(library.offered(ctx, data.id), own=False)


OPERATIONS = [gallery_list, gallery_show]
