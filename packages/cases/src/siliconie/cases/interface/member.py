"""A person's own cases (``member``): raising one with a place, following it, and saying it is solved."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, Limit, Page, command, page_of, query

from ..application import cases
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MEMBER = ["member"]
RAISE = "cases.raise"
PERMISSIONS = [RAISE]


@dataclass
class RaiseCase:
    title: str
    description: str = ""
    category: str = ""
    priority: str = "medium"
    confidential: bool = False  # only those who handle it see it


@command("cases.mine.raise", permission=RAISE, audiences=MEMBER, limits=(Limit(20, 3600, per="actor"),))
def mine_raise(ctx: Context, data: RaiseCase) -> dict[str, Any]:
    """Raise a case with this place, where it takes cases from its members (setting ``cases.members_may_raise``)."""
    if not ctx.settings("cases.members_may_raise"):
        raise Forbidden(code="cases_not_taken")
    with refusals():
        return shapes.raised(cases.raise_case(ctx, vars(data), staff=False))


@dataclass
class Mine(Page):
    everywhere: bool = False  # in every place, not only this one


@query("cases.mine.list", permission=RAISE, audiences=MEMBER)
def mine_list(ctx: Context, data: Mine) -> dict[str, Any]:
    """The cases the caller raised."""
    place = None if data.everywhere else ctx.container.id
    return page_of(ctx, lambda after, limit: store().cases.raised_by(ctx.actor.id, place, after, limit), data,
                   shapes.raised)


@dataclass
class One:
    id: UUID


@query("cases.mine.show", permission=RAISE, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.raised(cases.get(ctx, data.id, raised=True))


@dataclass
class Solved:
    id: UUID
    solved: bool = True  # False: it is not, open it again


@command("cases.mine.answer", permission=RAISE, audiences=MEMBER)
def mine_answer(ctx: Context, data: Solved) -> dict[str, Any]:
    """Say a resolved case is solved (it is closed), or that it is not (it is open again)."""
    with refusals():
        c = cases.get(ctx, data.id, raised=True)
        if c.status != e.RESOLVED:
            from ..domain.errors import Refused

            raise Refused("case_not_resolved")
        return shapes.raised(cases.move(ctx, data.id, e.CLOSED if data.solved else e.OPEN, raised=True))


OPERATIONS = [mine_raise, mine_list, mine_show, mine_answer]
