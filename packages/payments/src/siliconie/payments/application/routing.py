"""Finding and using the providers installed: which one carries a payment here, and the answers they send back.

Payments know no provider by name. A provider package registers a plug-in of ``payments.provider`` (see
``ports.Provider``). A payment goes to the first provider ready that takes its method, currency and network, in
the order the setting ``payments.providers`` gives, which a place may set for itself, such as
``["azampay"]``; with no choice, every provider installed, in the order they are installed. A payment stays with
the provider that took it.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, Incoming, NotFound
from siliconie.kernel.isolation import system_context

from ..domain import rules
from ..domain.entities import BANK, CHARGE
from .ports import NotSetUp, Outcome, Provider, providers, store

log = logging.getLogger("siliconie.payments")

PROVIDERS = "payments.providers"


def package_of(provider: Provider) -> str:
    """The package a provider comes from: ``siliconie.azampay.infrastructure…`` is ``azampay``."""
    parts = type(provider).__module__.split(".")
    return parts[1] if len(parts) > 1 and parts[0] == "siliconie" else parts[0]


def chosen(ctx: Context) -> list[str] | None:
    value = ctx.settings(PROVIDERS)
    return [str(v) for v in value] if isinstance(value, list) and value else None


def route(ctx: Context) -> list[str]:
    """The providers payments go to here, in the order they are tried."""
    return rules.route(list(providers()), chosen(ctx))


def is_ready(ctx: Context, provider: Provider, method: str = "") -> bool:
    try:
        return bool(provider.ready_for(ctx, method) if method else provider.ready(ctx))
    except Exception:  # a provider that cannot even tell is not ready
        log.warning("the payment provider %s could not tell whether it is ready", provider.plugin, exc_info=True)
        return False


def takes(provider: Provider, kind: str, method: str, currency: str, network: str) -> bool:
    if kind != CHARGE and not provider.payouts:
        return False
    methods = provider.methods if kind == CHARGE or provider.payout_methods is None else provider.payout_methods
    networks = provider.banks if method == BANK else provider.networks
    return rules.serves(methods, provider.currencies, networks, method, currency, network)


def carrier(ctx: Context, kind: str, method: str, currency: str, network: str,
            prefer: str = "") -> tuple[str, Provider]:
    """The provider that carries a payment here: the first one ready that takes it (``prefer`` first)."""
    found, order = providers(), route(ctx)
    if prefer in order:
        order = [prefer, *(n for n in order if n != prefer)]
    for name in order:
        if takes(found[name], kind, method, currency, network) and is_ready(ctx, found[name], method):
            return name, found[name]
    raise Conflict(code="payments_not_set_up")


def methods(ctx: Context, currency: str) -> list[str]:
    """How somebody can pay here in this currency: the methods some ready provider on the route takes."""
    out: list[str] = []
    for found in (providers()[name] for name in route(ctx)):
        out += [m for m in found.methods if m not in out and takes(found, CHARGE, m, currency, "")
                and is_ready(ctx, found, m)]
    return out


def overview(ctx: Context) -> dict[str, Any]:
    """Every provider installed, what it takes, whether it is set up here, and the order payments go to them."""
    order = route(ctx)
    items = [{"name": name, "package": package_of(p), "label": str(p.label or name), "methods": list(p.methods),
              "currencies": list(p.currencies), "networks": list(p.networks), "payouts": p.payouts,
              "payout_methods": list(p.methods if p.payout_methods is None else p.payout_methods),
              "banks": list(p.banks),
              "refunds": p.refunds, "callbacks": p.callbacks, "ready": is_ready(ctx, p),
              "ready_methods": [m for m in p.methods if is_ready(ctx, p, m)],
              "position": order.index(name) + 1 if name in order else None}
             for name, p in providers().items()]
    return {"items": items, "chosen": chosen(ctx), "route": order}


def _payment_of(name: str, outcome: Outcome):
    s = store()
    if outcome.id:
        try:
            p = s.payments.get(UUID(outcome.id))
        except ValueError:
            p = None
        if p is not None and p.provider == name:
            return p
    if outcome.provider_ref:
        found = s.payments.by_provider_ref(name, outcome.provider_ref)
        if found:
            return found[0]
    return None


def receive(ctx: Context, incoming: Incoming) -> int:
    """A provider's callback, at ``/hooks/payments.<provider>``: settle each payment it answers for, in the place
    the payment belongs to."""
    from . import payments

    name = incoming.name.partition(".")[2]
    provider = providers().get(name)
    if provider is None or not provider.callbacks:
        raise NotFound()
    try:
        outcomes = provider.receive(ctx, incoming)
    except NotSetUp:
        raise Forbidden() from None
    for outcome in outcomes:
        p = _payment_of(name, outcome)
        if p is None:
            log.warning("the payment provider %s answered for a payment it does not carry", name)
            continue
        with system_context(p.container_id) as there:
            if outcome.confirmed:
                payments.settle(there, p.id, outcome)
            else:  # only a sign that something changed: ask the provider, by its id when it gave one
                payments.note_ref(there, p.id, outcome.provider_ref)
                payments.check(there, p.id, again=False)
    return 200
