"""A person's own wallets, at the platform's root (``member``): what is in them, what moved them, topping up,
sending money to another person and withdrawing it to a phone.

Paying from a wallet is not an operation here: wherever payments are taken, such as an invoice or an order, choose
the method ``wallet``."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import wallets
from ..application.ports import refusals
from . import shapes

MEMBER = ["member"]
USE = "wallet.use"
PERMISSIONS = [USE]
TOP_UP = "wallet.top_up.start"
TOP_UP_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))
SEND = "wallet.send"
WITHDRAW = "wallet.withdrawal.start"
MOVE_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))
LOOKUP_LIMIT = (Limit(20, 60, per="actor"), Limit(200, 86400, per="actor"))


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
    phone: str = ""  # the mobile number that pays; for a card, your email or phone
    network: str = ""
    method: str = ""  # "card", or empty for mobile money
    payer: dict[str, str] = field(default_factory=dict)  # for a card: name, email, phone
    return_url: str = ""  # for a card: where the provider's page sends you back


@command(TOP_UP, permission=USE, audiences=MEMBER, limits=TOP_UP_LIMIT)
def top_up(ctx: Context, data: TopUp) -> dict[str, Any]:
    """Put money in your wallet from your phone, or by card on the provider's page at ``next_url``. It is there once
    it came: follow it with ``wallet.top_up.show``."""
    with refusals():
        t, page = wallets.top_up(ctx, data.currency, data.amount, data.phone, data.network, data.method, TOP_UP,
                                 payer=data.payer, return_url=data.return_url)
    return {**shapes.top_up(t), "next_url": page or None}


@dataclass
class One:
    id: UUID


@query("wallet.top_up.show", permission=USE, audiences=MEMBER)
def top_up_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.top_up(wallets.top_up_of_mine(ctx, data.id))


@dataclass
class Recipient:
    to: str  # their phone number (+255712345678), email address or @handle


@query("wallet.send.check", permission=USE, audiences=MEMBER, limits=LOOKUP_LIMIT)
def send_check(ctx: Context, data: Recipient) -> dict[str, Any]:
    """Who money sent to ``to`` would reach, by the name they show, to make sure before sending."""
    with refusals():
        found = wallets.recipient(ctx, data.to)
    summary = identity.actor(found)
    return {"person": found, "name": summary.display_name if summary else "",
            "handle": summary.handle if summary else None}


@dataclass
class Send:
    to: str  # their phone number, email address or @handle
    amount: str
    currency: str = "TZS"
    note: str = ""


@command(SEND, permission=USE, audiences=MEMBER, limits=MOVE_LIMIT)
def send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send money from your wallet to another person's, at once. They are told."""
    with refusals():
        out = wallets.send(ctx, data.to, data.currency, data.amount, data.note, SEND)
    return {"movement": shapes.movement(out["movement"]), "person": out["person"], "name": out["name"]}


@dataclass
class Withdraw:
    amount: str
    phone: str  # one you proved is yours
    currency: str = "TZS"
    network: str = ""


@command(WITHDRAW, permission=USE, audiences=MEMBER, limits=MOVE_LIMIT)
def withdraw(ctx: Context, data: Withdraw) -> dict[str, Any]:
    """Send money from your wallet to your phone. It leaves the wallet now, and comes back if the payout fails:
    follow it with ``wallet.withdrawal.show``. The payout fee, if any, comes off what the phone gets."""
    with refusals():
        return shapes.withdrawal(wallets.withdraw(ctx, data.currency, data.amount, data.phone, data.network,
                                                  WITHDRAW))


@query("wallet.withdrawal.show", permission=USE, audiences=MEMBER)
def withdrawal_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.withdrawal(wallets.withdrawal_of_mine(ctx, data.id))


OPERATIONS = [wallet_list, statement, top_up, top_up_show, send_check, send, withdraw, withdrawal_show]
