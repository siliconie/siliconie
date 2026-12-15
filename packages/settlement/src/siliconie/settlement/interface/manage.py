"""Settlement for a place's staff (``manage``): what it owes and is owed, by place, and paying it out."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import ledger
from ..application.ports import store
from . import shapes

MANAGE = ["manage"]
READ = "settlement.read"
PAY = "settlement.pay"
PERMISSIONS = [READ, PAY]
PLACES = ("place", "payer", "payee")  # the places named beside their ids in each answer


@query("settlement.balance.list", permission=READ, audiences=MANAGE)
def balance_list(ctx: Context) -> list[dict[str, Any]]:
    """Per other place and currency, the net of what is not paid out yet: ``owed`` positive, this place owes
    them; negative, they owe this place."""
    found = [shapes.balance(b) for b in ledger.balances(ctx.container.id)]
    return shapes.named(found, *PLACES)


@dataclass
class Entries(Page):
    other: UUID | None = None


@query("settlement.entry.list", permission=READ, audiences=MANAGE)
def entry_list(ctx: Context, data: Entries) -> dict[str, Any]:
    """What makes up the balances, newest first, with every place or one."""
    found = page_of(ctx, lambda after, limit: store().entries.page(ctx.container.id, data.other, after, limit), data,
                    shapes.entry)
    return shapes.named(found, *PLACES)


@dataclass
class Pay:
    other: UUID
    currency: str
    method: str  # cash, bank, mobile_money or other
    reference: str = ""
    note: str = ""
    account: str = ""  # for mobile money: the number to send to
    network: str = ""
    name: str = ""


@command("settlement.payout.create", permission=PAY, audiences=MANAGE)
def payout_create(ctx: Context, data: Pay) -> dict[str, Any]:
    """Pay another place what this place owes it, net, in a currency. Cash, bank or other records a payment made;
    mobile money sends it through payments."""
    found = shapes.payout(ledger.pay(ctx, data.other, data.currency, data.method, reference=data.reference,
                                     note=data.note, account=data.account, network=data.network, name=data.name))
    return shapes.named(found, *PLACES)


@query("settlement.payout.list", permission=READ, audiences=MANAGE)
def payout_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Payouts this place made or received, newest first."""
    found = page_of(ctx, lambda after, limit: store().payouts.page(ctx.container.id, after, limit), data,
                    shapes.payout)
    return shapes.named(found, *PLACES)


@dataclass
class ById:
    id: UUID


@query("settlement.payout.show", permission=READ, audiences=MANAGE)
def payout_show(ctx: Context, data: ById) -> dict[str, Any]:
    found = shapes.payout(ledger.get(ctx, data.id))
    return shapes.named(found, *PLACES)


OPERATIONS = [balance_list, entry_list, payout_create, payout_list, payout_show]
