"""Templates across the platform, for its moderators (``platform``): hide a bad one, whichever place shares it, and
show it again."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, Page, command, page_of, query

from ..application import library
from ..application.ports import refusals, store
from . import shapes

PLATFORM = ["platform"]
MODERATE = "templates.moderate"
PERMISSIONS = [MODERATE]


@query("templates.hidden.list", permission=MODERATE, audiences=PLATFORM)
def hidden_list(ctx: Context, data: Page) -> dict[str, Any]:
    """The hidden templates, newest first, with the reason and the place that shares each."""
    page = page_of(ctx, lambda after, limit: store().templates.page(after, limit, hidden=True), data, lambda t: t)
    names = containers.names({t.container_id for t in page["items"]})
    return {**page, "items": [{**shapes.brief(t), "from_place": names.get(t.container_id, "")}
                              for t in page["items"]]}


@dataclass
class Hide:
    id: UUID
    reason: str  # the place that shares it sees this


@command("templates.template.hide", permission=MODERATE, audiences=PLATFORM)
def template_hide(ctx: Context, data: Hide) -> dict[str, Any]:
    """Take a template shared with everyone off offer. The place that shares it can't undo this."""
    with refusals():
        return shapes.brief(library.hide(ctx, data.id, data.reason))


@dataclass
class One:
    id: UUID


@command("templates.template.unhide", permission=MODERATE, audiences=PLATFORM)
def template_unhide(ctx: Context, data: One) -> dict[str, Any]:
    """Offer a hidden template again, if its place still shares it."""
    with refusals():
        return shapes.brief(library.unhide(ctx, data.id))


OPERATIONS = [hidden_list, template_hide, template_unhide]
