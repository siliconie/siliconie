"""What a subscription may use: its copy of its plan's parameters, and the counters of the metered ones.

Another package asks before an action (``check``), records it (``consume``) and gives it back when undone
(``release``). A hard limit refuses what would pass it; a soft one allows it and says it is exceeded, leaving the
consequence to the asker. A counter that resets starts again at 0 in each new period.
"""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import Conflict, Invalid, NotFound

from ..domain import entities as e
from ..domain import rules
from .ports import store


def of(sub: e.Subscription) -> list[e.Usage]:
    return [rules.in_period(u, sub.period_start) for u in store().usages.of_subscription(sub.id)]


def subscription_with(container_id: UUID, person: UUID, key: str) -> e.Subscription | None:
    """The person's oldest live subscription in the place that has ``key``."""
    for sub in reversed(store().subscriptions.of_person(person, container_id)):
        if sub.grants_access and any(u.key == key for u in store().usages.of_subscription(sub.id)):
            return sub
    return None


def _amount(amount: int) -> int:
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise Invalid(fields={"amount": "invalid_number"})
    return amount


def _metered(sub: e.Subscription, key: str, *, lock: bool) -> e.Usage:
    u = store().usages.locked(sub.id, key) if lock else next(
        (x for x in store().usages.of_subscription(sub.id) if x.key == key), None)
    if u is None:
        raise NotFound(code="parameter_not_found")
    if u.value_type != "number":
        raise Conflict(code="parameter_not_metered")
    return rules.in_period(u, sub.period_start)


def check(sub: e.Subscription, key: str, amount: int = 1) -> e.Decision:
    """Would using ``amount`` more be allowed? Changes nothing."""
    return rules.evaluate(_metered(sub, key, lock=False), _amount(amount))


def consume(sub: e.Subscription, key: str, amount: int = 1) -> e.Decision:
    """Count ``amount`` more. Past a hard limit it is refused with ``limit_reached`` and nothing is counted."""
    if not sub.grants_access:
        raise Conflict(code="subscription_canceled")
    u = _metered(sub, key, lock=True)
    decision = rules.evaluate(u, _amount(amount))
    if not decision.allowed:
        raise Conflict(code="limit_reached")
    u.used = decision.used_after
    store().usages.save(u)
    return decision


def release(sub: e.Subscription, key: str, amount: int = 1) -> e.Usage:
    """Give back ``amount``, never below 0. A canceled subscription may give back too."""
    u = _metered(sub, key, lock=True)
    u.used = max(u.used - _amount(amount), 0)
    store().usages.save(u)
    return u
