"""Pay For Me for plans: ask others to pay a plan's price for you, through PayLink.

The price is the request's goal, fixed when it opens. When the request is funded, what it collected becomes the
requester's credit with the place and they are subscribed, as if they had paid themselves. If they cannot be (they
subscribed meanwhile, or the plan was archived), the money stays their credit. A request that closes without its
goal refunds everyone, as PayLink does.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, on
from siliconie.kernel.isolation import system_context
from siliconie.paylink.interface import api as paylink

from ..domain import entities as e
from ..domain.errors import Refused
from . import credit, plans, subscribing
from .checkout import person_of
from .ports import store

PURPOSE = "subscriptions.plan"


def ask(ctx: Context, plan_id: UUID, message: str = "") -> dict[str, Any]:
    person, plan = person_of(ctx), plans.find(plan_id)
    if not plans.visible(plan, person):
        raise NotFound(code="plan_not_found")
    if plan.free:
        raise Conflict(code="plan_is_free")
    if store().subscriptions.live_for(person, plan.id) is not None:
        raise Conflict(code="already_subscribed")
    with system_context(plan.container_id) as there:
        return paylink.ask(there, person, PURPOSE, str(plan.id), title=plan.name, amount=plan.price,
                           currency=plan.currency, message=message)


@on("paylink.request.funded")
def funded(ctx: Context, event: Any) -> None:
    if getattr(event, "purpose", "") != PURPOSE:
        return
    added = credit.add(event.container, event.requester, event.currency, Decimal(event.amount), e.PFM,
                       f"pfm:{event.request}", note="Pay For Me")
    plan = store().plans.get(UUID(event.reference))
    if not added or plan is None:
        return
    try:
        subscribing.start(ctx, event.requester, plan, source="pay_for_me")
    except Refused:
        pass  # the money stays their credit


LISTENERS = [funded]
