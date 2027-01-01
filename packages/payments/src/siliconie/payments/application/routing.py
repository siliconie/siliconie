"""Finding and using the providers installed: which one carries a payment here, and the answers they send back.

Payments know no provider by name. A provider package registers a plug-in of ``payments.provider`` (see
``ports.Provider``). A payment goes to the first provider ready that takes its method, currency and network, in
the order the setting ``payments.providers`` gives, which a place may set for itself, such as
``["azampay"]``; with no choice of its own, the platform's, else every provider installed, in the order they are
installed. A payment stays with the provider that took it.

Staff set providers up once, on the platform: a place that stands on its own (its own root, as a business made
from a template is) and has no setup of its own uses the platform's, for each provider that says so
(``platform_setup``; see ``setup_context``).

Provider rules (the setting ``payments.routes``) choose providers by what a payment is for: such as Selcom for
payment links and AzamPay for the till, or a card provider for card payments. Staff set them for the platform; a
business can have rules of its own, which come before the platform's. The most specific rule that matches decides
the order; with none, the order above.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, ContainerRef, Context, Forbidden, Incoming, NotFound
from siliconie.kernel.isolation import system_context

from ..domain import rules
from ..domain.entities import BANK, CHARGE
from .ports import NotSetUp, Outcome, Provider, now, providers, store

log = logging.getLogger("siliconie.payments")

PROVIDERS = "payments.providers"
ROUTES = "payments.routes"


def package_of(provider: Provider) -> str:
    """The package a provider comes from: ``siliconie.azampay.infrastructure…`` is ``azampay``."""
    parts = type(provider).__module__.split(".")
    return parts[1] if len(parts) > 1 and parts[0] == "siliconie" else parts[0]


def chosen(ctx: Context) -> list[str] | None:
    """The order of providers chosen here: the place's own, else the platform's."""
    from siliconie.kernel.settings import explain, resolve

    found = explain(PROVIDERS, ctx.container)
    value = found.value
    if found.source is None:
        ref = platform_ref()
        if ref is not None and ref.id not in ctx.container.path:
            value = resolve(PROVIDERS, ref)
    return [str(v) for v in value] if isinstance(value, list) and value else None


def platform_ref() -> ContainerRef | None:
    """The platform's container, where staff set the providers up."""
    from siliconie.container.interface import api as containers
    from siliconie.kernel import registry

    root = containers.root()
    return registry.one("kernel.container_directory").resolve(root.id) if root is not None else None


def setup_context(ctx: Context, provider: Provider, method: str = "") -> Context:
    """The context a provider reads its setup (settings and secrets) from for a payment here: the place's own when
    the provider is set up there, else the platform's, for a place that stands outside the platform. The payment
    itself always belongs to the place."""
    if not provider.platform_setup or _ready(ctx, provider, method):
        return ctx
    ref = platform_ref()
    if ref is None or ref.id in ctx.container.path:
        return ctx
    there = replace(ctx, container=ref)
    return there if _ready(there, provider, method) else ctx


def own_setup(ctx: Context, provider: Provider) -> bool:
    """Whether the place, or a container between it and the platform, keeps credentials of its own for the
    provider, so its money moves through its own account rather than the platform's."""
    from siliconie.kernel import registry

    plugin = str(getattr(provider, "plugin", "") or "")
    if not plugin:
        return False
    platform = platform_ref()
    path = list(ctx.container.path)
    if platform is not None and platform.id in path:
        path = path[path.index(platform.id) + 1:]
    secrets = registry.one("kernel.secret_store")
    return any(info.name.startswith((f"{plugin}.", f"{plugin}/")) for cid in path for info in secrets.list(cid))


def route(ctx: Context) -> list[str]:
    """The providers payments go to here, in the order they are tried."""
    return rules.route(list(providers()), chosen(ctx))


def rules_here(ctx: Context) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The provider rules here: the business's own, then the platform's (set on the platform container)."""
    from siliconie.kernel.settings import explain

    container = ctx.container
    own: list[dict[str, Any]] = []
    if container is not None and container.kind != "platform":
        found = explain(ROUTES, container)
        own = _rules(found.value) if found.source is not None else []
    return own, platform_rules()


def platform_rules() -> list[dict[str, Any]]:
    from siliconie.kernel import registry
    from siliconie.kernel.models import SettingValue

    directory = registry.one("kernel.container_directory")
    for row in SettingValue.objects.filter(key=ROUTES).only("container_id", "value"):
        ref = directory.resolve(row.container_id)
        if ref is not None and ref.kind == "platform":
            return _rules(row.value)
    return []


def write_rules(ctx: Context, container: UUID, value: list[dict[str, Any]]) -> None:
    """Keep provider rules on a container (the platform's, or a business's own); an empty list clears them."""
    from siliconie.kernel.kernel_operations import SettingChanged
    from siliconie.kernel.models import SettingValue
    from siliconie.kernel.settings import changed

    if value:
        SettingValue.objects.update_or_create(
            container_id=container, key=ROUTES,
            defaults={"value": value, "locked": False, "updated_by": ctx.actor.id, "updated_at": now()})
    else:
        SettingValue.objects.filter(container_id=container, key=ROUTES).delete()
    changed(ROUTES)
    ctx.changed("rules", resource=container)
    ctx.emit(SettingChanged(key=ROUTES, container=container, locked=False))


def _rules(value: Any) -> list[dict[str, Any]]:
    try:
        return rules.check_rules(value)
    except ValueError:  # a value stored before a check existed: no rules rather than a broken payment
        log.warning("the provider rules stored are not valid; they are ignored")
        return []


def ordered(ctx: Context, kind: str, method: str, purpose: str = "") -> list[str]:
    """The providers tried for this payment, in order: the matching rule's, else the order of the place."""
    own, platform = rules_here(ctx)
    picked = rules.pick_rule(own, purpose, kind, method)
    if picked is None:
        picked = rules.pick_rule(platform, purpose, kind, method)
    installed = providers()
    return [n for n in picked if n in installed] if picked is not None else route(ctx)


def is_ready(ctx: Context, provider: Provider, method: str = "") -> bool:
    """Whether a provider can carry a payment here, set up by the place or by the platform."""
    return _ready(setup_context(ctx, provider, method), provider, method)


def _ready(ctx: Context, provider: Provider, method: str = "") -> bool:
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


SANDBOX = "payments.sandbox"


def sandbox_on(ctx: Context) -> bool:
    return bool(ctx.settings(SANDBOX))


def carrier(ctx: Context, kind: str, method: str, currency: str, network: str,
            prefer: str = "", purpose: str = "", test: bool = False) -> tuple[str, Provider]:
    """The provider that carries a payment here: the first one ready that takes it (``prefer`` first). A test
    payment goes only to a sandbox provider, whatever the rules say."""
    found = providers()
    if test:
        if sandbox_on(ctx):
            for name, p in found.items():
                if p.sandbox and takes(p, kind, method, currency, network):
                    return name, p
        raise Conflict(code="test_payments_off")
    order = ordered(ctx, kind, method, purpose)
    if prefer in order:
        order = [prefer, *(n for n in order if n != prefer)]
    for name in order:
        if takes(found[name], kind, method, currency, network) and is_ready(ctx, found[name], method):
            return name, found[name]
    raise Conflict(code="payments_not_set_up")


def card_fields(ctx: Context, currency: str, purpose: str = "") -> list[str]:
    """What a card payment here needs from the payer beyond an email and a name: the fields of the provider that
    would carry it. Empty when none would, or when it needs nothing more."""
    try:
        _, provider = carrier(ctx, CHARGE, "card", currency, "", purpose=purpose)
    except Conflict:
        return []
    return list(provider.card_fields)


def methods(ctx: Context, currency: str, test: bool = False) -> list[str]:
    """How somebody can pay here in this currency: the methods some ready provider on the route takes (for a
    test payment, a sandbox provider)."""
    out: list[str] = []
    if test:
        if not sandbox_on(ctx):
            return out
        for p in providers().values():
            if p.sandbox:
                out += [m for m in p.methods if m not in out and takes(p, CHARGE, m, currency, "")]
        return out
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
              "refunds": p.refunds, "callbacks": p.callbacks, "sandbox": p.sandbox, "ready": is_ready(ctx, p),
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
        outcomes = provider.receive(setup_context(ctx, provider), incoming)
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
