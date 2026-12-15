"""Customs for a place's staff. As a clearing agent (``customs.clear``): its tariff, and declarations from draft
to cleared. As a client (``customs.read``): the declarations an agent lodged for the place."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import declarations as work
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
CLEAR = "customs.clear"
READ = "customs.read"
PERMISSIONS = [CLEAR, READ]
PLACES = ("agent", "client")  # the places named beside their ids in each answer


@query("customs.tariff.list", permission=CLEAR, audiences=MANAGE)
def tariff_list(ctx: Context) -> list[dict[str, Any]]:
    return [shapes.rate(r) for r in store().rates.of(ctx.container.id)]


@dataclass
class SetRate:
    hs_prefix: str  # a chapter (09), heading (0901) or a longer code; the longest match wins
    duty: str = "0"  # percent
    excise: str = "0"
    vat: str = "0"
    label: str = ""


@command("customs.tariff.set", permission=CLEAR, audiences=MANAGE)
def tariff_set(ctx: Context, data: SetRate) -> dict[str, Any]:
    """Set the rates for an HS code prefix, as the place works with them."""
    return shapes.rate(work.set_rate(ctx.container.id, vars(data)))


@dataclass
class Prefix:
    hs_prefix: str


@command("customs.tariff.remove", permission=CLEAR, audiences=MANAGE)
def tariff_remove(ctx: Context, data: Prefix) -> dict[str, Any]:
    return {"removed": work.remove_rate(ctx.container.id, data.hs_prefix)}


@dataclass
class Create:
    direction: str  # import or export
    lines: list[dict[str, Any]]  # hs_code, description, origin (country), quantity, value
    client: UUID | None = None  # the place it is for; the agent's own place when empty
    currency: str = "TZS"
    freight: str = "0"
    insurance: str = "0"
    fee: str = "0"  # the agent's fee
    reference: str = ""
    subject_type: str = ""  # what it clears, such as freight.booking
    subject_id: str = ""
    note: str = ""


@command("customs.declaration.create", permission=CLEAR, audiences=MANAGE)
def declaration_create(ctx: Context, data: Create) -> dict[str, Any]:
    """A draft, with the duties worked out from the tariff so far."""
    found = shapes.declaration(work.create(ctx, vars(data)))
    return shapes.named(found, *PLACES)


@dataclass
class Change:
    id: UUID
    lines: list[dict[str, Any]] | None = None
    freight: str | None = None
    insurance: str | None = None
    fee: str | None = None
    reference: str | None = None
    note: str | None = None


@command("customs.declaration.update", permission=CLEAR, audiences=MANAGE)
def declaration_update(ctx: Context, data: Change) -> dict[str, Any]:
    given = {k: v for k, v in vars(data).items() if k != "id" and v is not None}
    found = shapes.declaration(work.change(ctx, data.id, given))
    return shapes.named(found, *PLACES)


@dataclass
class One:
    id: UUID


@command("customs.declaration.submit", permission=CLEAR, audiences=MANAGE)
def declaration_submit(ctx: Context, data: One) -> dict[str, Any]:
    """Lodged with customs; every HS code needs a rate in the tariff."""
    found = shapes.declaration(work.submit(ctx, data.id))
    return shapes.named(found, *PLACES)


@dataclass
class Assess:
    id: UUID
    entry_number: str
    duties: str = ""  # what customs asked, when it differs from what was worked out


@command("customs.declaration.assess", permission=CLEAR, audiences=MANAGE)
def declaration_assess(ctx: Context, data: Assess) -> dict[str, Any]:
    """Customs assessed it: the client then owes the duties and the agent's fee (settlement)."""
    found = shapes.declaration(work.assess(ctx, data.id, data.entry_number, data.duties))
    return shapes.named(found, *PLACES)


@dataclass
class Reason:
    id: UUID
    reason: str = ""


@command("customs.declaration.hold", permission=CLEAR, audiences=MANAGE)
def declaration_hold(ctx: Context, data: Reason) -> dict[str, Any]:
    """Customs stopped it, for an inspection or a query."""
    found = shapes.declaration(work.hold(ctx, data.id, data.reason))
    return shapes.named(found, *PLACES)


@command("customs.declaration.clear", permission=CLEAR, audiences=MANAGE)
def declaration_clear(ctx: Context, data: Reason) -> dict[str, Any]:
    """Customs let the goods go; a warehouse holding them in bond lets them out."""
    found = shapes.declaration(work.clear(ctx, data.id, data.reason))
    return shapes.named(found, *PLACES)


@command("customs.declaration.withdraw", permission=CLEAR, audiences=MANAGE)
def declaration_withdraw(ctx: Context, data: Reason) -> dict[str, Any]:
    found = shapes.declaration(work.withdraw(ctx, data.id, data.reason))
    return shapes.named(found, *PLACES)


@dataclass
class Listing(Page):
    status: str = ""


@query("customs.declaration.list", permission=CLEAR, audiences=MANAGE)
def declaration_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The declarations the place makes, newest first."""
    found = page_of(ctx, lambda after, limit: work.listed(ctx.container.id, "agent", data.status, after, limit),
                    data, shapes.declaration)
    return shapes.named(found, *PLACES)


@query("customs.declaration.show", permission=CLEAR, audiences=MANAGE)
def declaration_show(ctx: Context, data: One) -> dict[str, Any]:
    found = shapes.declaration(work.of_agent(ctx, data.id))
    return shapes.named(found, *PLACES)


@query("customs.declaration.mine", permission=READ, audiences=MANAGE)
def declaration_mine(ctx: Context, data: Listing) -> dict[str, Any]:
    """Declarations agents lodged for the place, newest first (drafts are the agent's own)."""
    found = page_of(ctx, lambda after, limit: work.listed(ctx.container.id, "client", data.status, after, limit),
                    data, shapes.declaration)
    return shapes.named(found, *PLACES)


OPERATIONS = [tariff_list, tariff_set, tariff_remove, declaration_create, declaration_update, declaration_submit,
              declaration_assess, declaration_hold, declaration_clear, declaration_withdraw, declaration_list,
              declaration_show, declaration_mine]
