"""The steps a place wants for each kind of thing."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from siliconie.container.interface import api as containers

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import people
from .events import FlowChanged
from .ports import now, store, subject_of


def reaching(ctx: Context, subject_type: str) -> e.Flow | None:
    """The flow that counts here, the place's own or one above; None for the usual one."""
    places = people.reach(ctx.container)
    return rules.reaching(store().flows.among(places, subject_type), places)


def _fixed_above(ctx: Context, subject_type: str) -> None:
    above = people.reach(ctx.container)[:-1]
    if any(f.fixed for f in store().flows.among(above, subject_type).values()):
        raise Refused("approval_flow_fixed")


def put(ctx: Context, subject_type: str, steps: Any, currency: str, fixed: bool) -> e.Flow:
    subject_of(subject_type)
    _fixed_above(ctx, subject_type)
    checked = rules.steps(steps)
    for n, step in enumerate(checked, start=1):
        if not all(containers.is_member(p, ctx.container.id, through_ancestors=True) for p in step.people):
            raise Rejected(f"steps.{n}.people", "approval_person_not_member")
    flow = e.Flow(id=new_id(), container_id=ctx.container.id, subject_type=subject_type, steps=checked,
                  currency=rules.currency(currency, required=any(s.above is not None for s in checked)), fixed=fixed,
                  updated_by=ctx.actor.id, updated_at=now())
    store().flows.put(flow)
    ctx.emit(FlowChanged(container=ctx.container.id, subject_type=subject_type, by=ctx.actor.id))
    return flow


def clear(ctx: Context, subject_type: str) -> e.Flow | None:
    """Drop the place's own flow; answers the one that counts from now on."""
    if store().flows.remove(ctx.container.id, subject_type):
        ctx.emit(FlowChanged(container=ctx.container.id, subject_type=subject_type, by=ctx.actor.id))
    return reaching(ctx, subject_type)
