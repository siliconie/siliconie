"""A person's own wallets, at the platform's root (``member``): what is in them, what moved them, and topping up.

Paying from a wallet is not an operation here: wherever payments are taken, such as an invoice or an order, choose
the method ``wallet``."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import wallets
from ..application.ports import refusals
from . import shapes

MEMBER = ["member"]
USE = "wallet.use"
PERMISSIONS = [USE]
TOP_UP = "wallet.top_up.start"
TOP_UP_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))


@query("wallet.list", permission=USE, audiences=MEMBER)
def wallet_list(ctx: Context) -> dict[str, Any]:
    """Your wallets, one for each currency you used, with what is in them."""
    return {"items": [shapes.wallet(w, wallets.balance(w)) for w in wallets.mine(ctx)]}


@dataclass
class Statement(Page):
    wallet: UUID | None = None


@query("wallet.statement", permission=USE, audiences=MEMBER)
def statement(ctx: Context, data: Statement) -> dict[str, Any]:
    """What moved a wallet's money, newest first, with where it was spent."""
    with refusals():
        w = wallets.of_mine(ctx, data.wallet)
    return containers.with_names(page_of(ctx, lambda before, limit: wallets.statement(w.id, before, limit), data,
                                         shapes.movement), "place")


@dataclass
class TopUp:
    amount: str
    currency: str = "TZS"
    phone: str = ""  # the mobile number that pays
    network: str = ""
    method: str = ""  # empty: mobile money


@command(TOP_UP, permission=USE, audiences=MEMBER, limits=TOP_UP_LIMIT)
def top_up(ctx: Context, data: TopUp) -> dict[str, Any]:
    """Put money in your wallet from your phone. It is there once it came: follow it with
    ``wallet.top_up.show``."""
    with refusals():
        return shapes.top_up(wallets.top_up(ctx, data.currency, data.amount, data.phone, data.network, data.method,
                                            TOP_UP))


@dataclass
class One:
    id: UUID


@query("wallet.top_up.show", permission=USE, audiences=MEMBER)
def top_up_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.top_up(wallets.top_up_of_mine(ctx, data.id))


OPERATIONS = [wallet_list, statement, top_up, top_up_show]
