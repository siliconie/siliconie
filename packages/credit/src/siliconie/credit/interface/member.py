"""Credit for the customer, at the platform's root (``member``): what they owe each place, and paying it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.finance.interface import api as finance
from siliconie.kernel import Context, Limit, Page, command, page_of, query
from siliconie.kernel.isolation import system_context

from ..application import ledger, repaying
from ..application.ports import refusals
from . import shapes

MEMBER = ["member"]
MINE = "credit.mine"
PERMISSIONS = [MINE]
PAY_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))
PAY = "credit.mine.pay"


def _account(c: Any) -> dict[str, Any]:
    with system_context(c.container_id) as there:
        return {**shapes.account(c, finance.currency(there)), "place": c.container_id}


@query("credit.mine", permission=MINE, audiences=MEMBER)
def mine(ctx: Context, data: Page) -> dict[str, Any]:
    """Every place where you buy on credit, and what you owe there. Below zero, they owe you."""
    return containers.with_names(page_of(ctx, lambda after, limit: repaying.mine(ctx, after, limit), data, _account),
                                 "place")


@dataclass
class MyStatement(Page):
    customer: UUID | None = None  # the ``id`` that credit.mine shows


@query("credit.mine.statement", permission=MINE, audiences=MEMBER)
def statement(ctx: Context, data: MyStatement) -> dict[str, Any]:
    """All that changed what you owe a place, newest first."""
    with refusals():
        c = repaying.of_mine(ctx, data.customer)
        with system_context(c.container_id) as there:
            # the page is signed for the person's own context, not the place's
            return page_of(ctx, lambda before, limit: ledger.history(there, c.id, before, limit), data, shapes.line)


@dataclass
class Pay:
    customer: UUID
    amount: str = ""  # empty: all you owe
    phone: str = ""  # the number that pays; empty: the one the place has for you
    network: str = ""


@command(PAY, permission=MINE, audiences=MEMBER, limits=PAY_LIMIT)
def pay(ctx: Context, data: Pay) -> dict[str, Any]:
    """Pay back on your phone. It counts once the money has come: follow it with ``credit.mine.repayment``."""
    with refusals():
        return shapes.repayment(repaying.pay_mine(ctx, data.customer, data.amount, data.phone, data.network, PAY))


@dataclass
class One:
    id: UUID


@query("credit.mine.repayment", permission=MINE, audiences=MEMBER)
def repayment(ctx: Context, data: One) -> dict[str, Any]:
    """What became of a payment asked of you."""
    with refusals():
        return shapes.repayment(repaying.repayment_of_mine(ctx, data.id))


@dataclass
class Leave:
    customer: UUID


@command("credit.mine.leave", permission=MINE, audiences=MEMBER)
def leave(ctx: Context, data: Leave) -> dict[str, Any]:
    """This is not you, or you no longer want to see it. What is owed stays with the place."""
    with refusals():
        repaying.leave(ctx, data.customer)
    return {"left": True}


OPERATIONS = [mine, statement, pay, repayment, leave]
