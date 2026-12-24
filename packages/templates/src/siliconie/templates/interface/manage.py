"""Templates for a place's staff (``manage``): share the place's own templates, and make things from templates in
the place."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import library
from ..application.ports import kinds, refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, USE = "templates.read", "templates.manage", "templates.use"
PERMISSIONS = [READ, WRITE, USE]


@query("templates.kind.list", permission=READ, audiences=MANAGE)
def kind_list(ctx: Context, data: Page) -> dict[str, Any]:
    """The kinds of thing that can be made from templates here."""
    return {"items": [{"key": k.key, "label": str(k.label)} for k in kinds()]}


@dataclass
class Listing(Page):
    status: str = ""
    kind: str = ""


@query("templates.template.list", permission=READ, audiences=MANAGE)
def template_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's own templates, newest first."""
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_template_status")
    return page_of(ctx, lambda after, limit: store().templates.page(
        after, limit, place=ctx.container.id, statuses=[data.status] if data.status else [],
        kinds=[data.kind] if data.kind else []), data, shapes.brief)


@dataclass
class One:
    id: UUID


@query("templates.template.show", permission=READ, audiences=MANAGE)
def template_show(ctx: Context, data: One) -> dict[str, Any]:
    """One of the place's templates, with its draft and versions."""
    with refusals():
        return shapes.template(library.own(ctx, data.id), own=True)


@dataclass
class Create:
    kind: str
    name: str
    summary: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    visibility: str = e.PLACE  # place (only here) or everyone (the gallery)
    payload: dict[str, Any] | None = None  # what it makes, as the kind describes it
    source: str = ""  # or: start from something the place has, by its id


@command("templates.template.create", permission=WRITE, audiences=MANAGE)
def template_create(ctx: Context, data: Create) -> dict[str, Any]:
    """Draft a template, from content you give or from something the place has."""
    with refusals():
        return shapes.template(library.create(ctx, vars(data)), own=True)


@dataclass
class Update:
    id: UUID
    name: str | None = None
    summary: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    visibility: str | None = None
    payload: dict[str, Any] | None = None


@command("templates.template.update", permission=WRITE, audiences=MANAGE)
def template_update(ctx: Context, data: Update) -> dict[str, Any]:
    """Change a template or its draft. Published versions stay as they were."""
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    with refusals():
        return shapes.template(library.update(ctx, data.id, given), own=True)


@dataclass
class Publish:
    id: UUID
    notes: str = ""  # what changed


@command("templates.template.publish", permission=WRITE, audiences=MANAGE)
def template_publish(ctx: Context, data: Publish) -> dict[str, Any]:
    """Keep the draft as the template's next version, offered to those it is shared with."""
    with refusals():
        library.publish(ctx, data.id, data.notes)
        return shapes.template(library.own(ctx, data.id), own=True)


@command("templates.template.withdraw", permission=WRITE, audiences=MANAGE)
def template_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    """Stop offering a template. What was made from it stays."""
    with refusals():
        return shapes.template(library.withdraw(ctx, data.id), own=True)


@command("templates.template.remove", permission=WRITE, audiences=MANAGE)
def template_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Remove a template never published. A published one is withdrawn instead."""
    with refusals():
        library.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Copy:
    template: UUID
    name: str = ""


@command("templates.template.copy", permission=WRITE, audiences=MANAGE)
def template_copy(ctx: Context, data: Copy) -> dict[str, Any]:
    """Copy a template you may use into a draft of the place's own, to change and share."""
    with refusals():
        return shapes.template(library.copy(ctx, data.template, data.name), own=True)


@dataclass
class Make:
    template: UUID
    version: int | None = None  # the latest if not said
    name: str = ""  # what to call what is made; the template's name if not said


@command("templates.template.make", permission=USE, audiences=MANAGE)
def template_make(ctx: Context, data: Make) -> dict[str, Any]:
    """Make something in this place from a template. You also need what that kind of thing asks for here."""
    with refusals():
        return shapes.made(library.make(ctx, data.template, number=data.version, name=data.name))


@query("templates.made.list", permission=READ, audiences=MANAGE)
def made_list(ctx: Context, data: Page) -> dict[str, Any]:
    """What this place made from templates, newest first."""
    return page_of(ctx, lambda after, limit: store().made.page(ctx.container.id, after, limit), data, shapes.made)


OPERATIONS = [kind_list, template_list, template_show, template_create, template_update, template_publish,
              template_withdraw, template_remove, template_copy, template_make, made_list]
