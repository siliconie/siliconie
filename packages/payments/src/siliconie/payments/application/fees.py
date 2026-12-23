"""Fee rules, for platform staff, and the fee a movement of a place's money costs. Fees apply only while the
platform holds the place's money (see ``ledger``)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, new_id, registry

from ..domain import fees as f
from ..domain import rules
from ..domain.entities import CHARGE, PAYOUT
from ..domain.errors import Rejected
from . import routing
from .ports import now, providers, refusals, store

COLLECT, PAYOUT_FEE = f.COLLECT, f.PAYOUT
KIND = {f.COLLECT: CHARGE, f.PAYOUT: PAYOUT}


def owed(direction: str, provider: str, method: str, currency: str, place: UUID, amount: Decimal) -> Decimal:
    """The fee for moving ``amount`` of a place's money; nothing when the platform does not hold it."""
    if not store().ledger.in_custody(place):
        return f.ZERO
    rule = f.closest(store().fees.all(direction), direction, provider, method, currency, place)
    return f.fee(rule, amount)


def put(ctx: Context, direction: str, *, provider: str = "", method: str = "", currency: str = "",
        place: UUID | None = None, percent: Any = 0, flat: Any = 0, least: Any = None,
        most: Any = None) -> f.FeeRule:
    """Set what a movement costs. Setting it again for the same direction, provider, method, currency and place
    replaces the rule."""
    if provider and provider not in providers():
        raise NotFound(code="payment_provider_not_found")
    if place is not None and registry.one("kernel.container_directory").resolve(place) is None:
        raise NotFound(code="place_not_found")
    with refusals():
        rule = f.clean(f.FeeRule(id=new_id(), direction=direction, provider=provider, method=method,
                                 currency=rules.clean_currency(currency) if currency else "", container_id=place,
                                 updated_by=ctx.actor.id if ctx.actor.is_a("person") else None,
                                 updated_at=now()), percent, flat, least, most)
    return store().fees.put(rule)


def remove(ctx: Context, rule_id: UUID) -> None:
    if not store().fees.remove(rule_id):
        raise NotFound(code="fee_rule_not_found")


def quote(ctx: Context, direction: str, amount: Any, *, method: str, currency: str, network: str,
          purpose: str = "") -> dict[str, Any]:
    """What moving ``amount`` would cost here now, and through which provider."""
    with refusals():
        if direction not in f.DIRECTIONS:
            raise Rejected("direction", "invalid_direction")
        amount, method = rules.clean_amount(amount), rules.clean_method(method)
        currency = rules.clean_currency(currency)
    provider, _ = routing.carrier(ctx, KIND[direction], method, currency, rules.clean_network(network),
                                  purpose=purpose)
    fee = owed(direction, provider, method, currency, ctx.container.id, amount)
    return {"direction": direction, "amount": str(amount), "fee": str(fee), "net": str(amount - fee),
            "currency": currency, "provider": provider, "payable": amount - fee > f.ZERO}
