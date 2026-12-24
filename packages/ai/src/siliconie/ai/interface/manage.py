"""AI for a place's staff (``manage``): which providers are ready, and how much the place uses. Switching AI on,
choosing tasks and providers, and limits are settings (``ai.*``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Page, page_of, query

from ..application import helping
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
SEE, SETUP = "ai.usage", "ai.setup"
PERMISSIONS = [SEE, SETUP]


@dataclass
class Nothing:
    pass


@query("ai.provider.list", permission=SEE, audiences=MANAGE)
def provider_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The AI providers in the order they are asked here, whether each has a key here, and what the place allows."""
    return {"enabled": bool(ctx.settings("ai.enabled")), "tasks": helping.allowed_tasks(ctx),
            "items": helping.ready(ctx)}


@query("ai.usage.show", permission=SEE, audiences=MANAGE)
def usage_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Requests this month against the place's limit, and tokens by provider."""
    return helping.usage(ctx)


@dataclass
class Listing(Page):
    task: str = ""


@query("ai.request.list", permission=SEE, audiences=MANAGE)
def request_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """Requests made here, newest first: who asked for what and how it went. Never the text or the answer."""
    with refusals():
        if data.task and data.task not in e.TASKS:
            raise Rejected("task", "invalid_task")
    return page_of(ctx, lambda after, limit: store().drafts.page(ctx.container.id, after, limit, task=data.task),
                   data, shapes.used)


OPERATIONS = [provider_list, usage_show, request_list]
