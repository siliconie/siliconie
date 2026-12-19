"""Approvals for a place's staff (``manage``): the steps for each kind of thing, and deciding what waits."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query, types

from ..application import flows, people, requests
from ..application.people import DECIDE
from ..application.ports import SUBJECT, refusals, subject_of
from ..application.requests import READ
from ..domain import entities as e
from ..domain import rules
from . import shapes

MANAGE = ["manage"]
CONFIGURE = "approvals.configure"
PERMISSIONS = [READ, DECIDE, CONFIGURE]


# -- flows ----------------------------------------------------------------------------------------------------------
def _flow(ctx: Context, subject_type: str) -> dict[str, Any]:
    found = flows.reaching(ctx, subject_type)
    steps = rules.DEFAULT if found is None else found.steps
    return shapes.flow(subject_type, steps, found, ctx.container.id, people.short(ctx, steps))


@query("approvals.flow.list", permission=READ, audiences=MANAGE)
def flow_list(ctx: Context) -> dict[str, Any]:
    """Every kind of thing that can need approval, with the flow that counts here."""
    return {"items": [{"label": str(subject_of(t).label or t), **_flow(ctx, t)} for t in types.served(SUBJECT)]}


@dataclass
class SetFlow:
    subject_type: str
    steps: list[Any] = field(default_factory=list)  # {"title", "roles", "people", "needed", "above"}; none: no approval
    currency: str = ""  # what ``above`` is in
    fixed: bool = False  # places inside this one cannot set their own


@command("approvals.flow.set", permission=CONFIGURE, audiences=MANAGE)
def flow_set(ctx: Context, data: SetFlow) -> dict[str, Any]:
    """Set the steps for a kind of thing here and in the places inside. What already waits keeps its steps."""
    with refusals():
        flows.put(ctx, data.subject_type, data.steps, data.currency, data.fixed)
        return _flow(ctx, data.subject_type)


@dataclass
class Kind:
    subject_type: str


@command("approvals.flow.clear", permission=CONFIGURE, audiences=MANAGE)
def flow_clear(ctx: Context, data: Kind) -> dict[str, Any]:
    """Go back to the flow from above, or the usual one: an owner or manager agrees."""
    with refusals():
        subject_of(data.subject_type)
        flows.clear(ctx, data.subject_type)
        return _flow(ctx, data.subject_type)


# -- requests -------------------------------------------------------------------------------------------------------
def _page(ctx: Context, data: Page, fetch: Any) -> dict[str, Any]:
    found = page_of(ctx, fetch, data)
    return {**found, "items": shapes.requests(found["items"])}


@dataclass
class Filter(Page):
    status: str = ""  # waiting, approved, rejected or withdrawn; empty for all
    subject_type: str = ""


@query("approvals.request.list", permission=READ, audiences=MANAGE)
def request_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return _page(ctx, data, lambda after, limit: requests.listed(ctx, data.status, data.subject_type, after, limit))


@query("approvals.request.waiting", permission=DECIDE, audiences=MANAGE)
def request_waiting(ctx: Context, data: Page) -> dict[str, Any]:
    """What waits for the caller's own answer, the oldest first."""
    return _page(ctx, data, lambda after, limit: requests.for_me(ctx, after, limit))


@query("approvals.request.mine", permission=DECIDE, audiences=MANAGE)
def request_mine(ctx: Context, data: Page) -> dict[str, Any]:
    """What the caller asked for."""
    return _page(ctx, data, lambda after, limit: requests.by_me(ctx, after, limit))


def _full(ctx: Context, request: e.Request, decided: list[e.Decision]) -> dict[str, Any]:
    left = people.short(ctx, request.steps[request.current:], request.barred) if request.step else []
    return shapes.full(request, decided, requests.actions(ctx, request, decided), [n + request.current for n in left])


@dataclass
class One:
    id: UUID


@query("approvals.request.show", permission=DECIDE, audiences=MANAGE)
def request_show(ctx: Context, data: One) -> dict[str, Any]:
    """A request with its steps and who said what. ``can`` says what the caller may do."""
    with refusals():
        return _full(ctx, *requests.get(ctx, data.id))


@dataclass
class Decide:
    id: UUID
    answer: str  # approve or reject
    note: str = ""  # needed to reject


@command("approvals.request.decide", permission=DECIDE, audiences=MANAGE)
def request_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Answer for the step it waits at. The last approval carries the thing out, or fails and changes nothing."""
    with refusals():
        return _full(ctx, *requests.decide(ctx, data.id, data.answer, data.note))


@command("approvals.request.withdraw", permission=DECIDE, audiences=MANAGE)
def request_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    """Take back what you asked for, while it waits."""
    with refusals():
        return _full(ctx, *requests.withdraw(ctx, data.id))


OPERATIONS = [flow_list, flow_set, flow_clear, request_list, request_waiting, request_mine, request_show,
              request_decide, request_withdraw]
