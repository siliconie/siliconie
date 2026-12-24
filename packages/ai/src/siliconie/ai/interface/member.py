"""AI for the people of a place (``member`` and ``manage``): agree, ask, and apply or discard what AI wrote."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import helping
from ..application.ports import refusals, store
from . import shapes

BOTH = ["member", "manage"]
USE = "ai.use"
PERMISSIONS = [USE]


@dataclass
class Nothing:
    pass


@query("ai.consent.show", permission=USE, audiences=BOTH)
def consent_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Whether you agreed that AI may read what you give it here, and the tasks this place allows."""
    with refusals():
        return {**shapes.consent(helping.consent_of(ctx)), "enabled": bool(ctx.settings("ai.enabled")),
                "tasks": helping.allowed_tasks(ctx)}


@command("ai.consent.give", permission=USE, audiences=BOTH)
def consent_give(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Agree that AI may read what you give it in this place, to help you. You can take it back any time."""
    with refusals():
        return shapes.consent(helping.agree(ctx))


@command("ai.consent.take_back", permission=USE, audiences=BOTH)
def consent_take_back(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Stop AI reading what you give it here. What it already wrote for you stays yours to keep or discard."""
    with refusals():
        return shapes.consent(helping.take_back(ctx))


@dataclass
class Ask:
    task: str  # write, summarise, translate, rewrite or classify
    text: str = ""  # what to work on; for write, background
    instruction: str = ""  # what you want, in your words
    language: str = ""  # for translate: such as "Kiswahili"
    labels: list[str] = field(default_factory=list)  # for classify: the labels to choose from
    subject_kind: str = ""  # what it is about, such as "cases.case"
    subject_id: str = ""


@command("ai.ask", permission=USE, audiences=BOTH, limits=(Limit(60, 3600, per="actor"),))
def ask(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask AI for help. The answer comes back as a draft labelled as made with AI; it changes nothing until you
    apply it. Needs AI switched on here, the task allowed, and your agreement."""
    with refusals():
        return shapes.draft(helping.ask(ctx, vars(data)))


@query("ai.mine.list", permission=USE, audiences=BOTH)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """What AI wrote for you here, newest first."""
    with refusals():
        person = helping._person(ctx)
    return page_of(ctx, lambda after, limit: store().drafts.page(ctx.container.id, after, limit, person=person),
                   data, shapes.draft)


@dataclass
class One:
    id: UUID


@query("ai.draft.show", permission=USE, audiences=BOTH)
def draft_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.draft(helping.mine(ctx, data.id))


@command("ai.draft.apply", permission=USE, audiences=BOTH)
def draft_apply(ctx: Context, data: One) -> dict[str, Any]:
    """Take what AI wrote. Use it as you would your own words: it is yours now."""
    with refusals():
        return shapes.draft(helping.apply(ctx, data.id))


@command("ai.draft.discard", permission=USE, audiences=BOTH)
def draft_discard(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.draft(helping.discard(ctx, data.id))


OPERATIONS = [consent_show, consent_give, consent_take_back, ask, mine_list, draft_show, draft_apply,
              draft_discard]
