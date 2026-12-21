"""People's wallets for platform staff (the ``platform`` audience): look one up, and freeze it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, Page, command, page_of, query

from ..application import wallets
from ..application.ports import refusals, store
from . import shapes

PLATFORM = ["platform"]
READ = "wallet.platform.read"
FREEZE = "wallet.platform.freeze"
PERMISSIONS = [READ, FREEZE]


@dataclass
class Person:
    person: UUID


@query("wallet.platform.wallets", permission=READ, audiences=PLATFORM)
def of_person(ctx: Context, data: Person) -> dict[str, Any]:
    """A person's wallets, with what is in them."""
    return {"items": [shapes.wallet(w, wallets.balance(w)) for w in store().wallets.of_person(data.person)]}


@dataclass
class Statement(Page):
    wallet: UUID | None = None


@query("wallet.platform.statement", permission=READ, audiences=PLATFORM)
def statement(ctx: Context, data: Statement) -> dict[str, Any]:
    if data.wallet is None:
        raise Invalid(fields={"wallet": "required"})
    return page_of(ctx, lambda before, limit: wallets.statement(data.wallet, before, limit), data, shapes.movement)


@dataclass
class Freeze:
    id: UUID
    reason: str = ""


@command("wallet.platform.freeze", permission=FREEZE, audiences=PLATFORM)
def freeze(ctx: Context, data: Freeze) -> dict[str, Any]:
    """Nothing can be paid from the wallet or put in it, until it is unfrozen. Refunds still come back."""
    reason = " ".join(data.reason.split())
    if not reason:
        raise Invalid(fields={"reason": "required"})
    with refusals():
        w = wallets.freeze(data.id, True, reason[:300])
    return shapes.wallet(w, wallets.balance(w))


@command("wallet.platform.unfreeze", permission=FREEZE, audiences=PLATFORM)
def unfreeze(ctx: Context, data: Freeze) -> dict[str, Any]:
    with refusals():
        w = wallets.freeze(data.id, False, "")
    return shapes.wallet(w, wallets.balance(w))


OPERATIONS = [of_person, statement, freeze, unfreeze]
