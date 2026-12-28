"""Finding and using the providers installed: which channels exist, which providers send each one here, and in
what order; sending through them with fallback; and reading their delivery receipts.

Notifications knows no provider by name. A provider package registers a plug-in of ``notifications.provider``
(see ``ports.Provider``); the channels are whatever the providers serve. Which providers send a channel, and in
what order, is the setting ``notifications.routes``, which a place may set for itself:

    {"sms": ["bong_sms", "other_sms"], "email": ["heymail"]}

A channel with no choice is sent by every provider serving it, in the order they are installed.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from siliconie.kernel import Context, Forbidden, Incoming, Invalid, NotFound, new_id

from ..domain import rules
from ..domain.entities import ADDRESS_OF, ANY_CHANNEL, DELIVERED, FAILED, Dispatch
from .ports import AddressGone, NotSetUp, Outgoing, Provider, Sent, now, providers, store

log = logging.getLogger("siliconie.notifications")

ROUTES = "notifications.routes"


def package_of(provider: Provider) -> str:
    """The package a provider comes from: ``siliconie.bong_sms.infrastructure…`` is ``bong_sms``."""
    parts = type(provider).__module__.split(".")
    return parts[1] if len(parts) > 1 and parts[0] == "siliconie" else parts[0]


def catalog() -> dict[str, list[str]]:
    """Every channel some provider serves, with its providers in the order they are installed. Providers for any
    channel come last, under each channel the others serve and the ones the hub knows how to address."""
    found = providers()
    channels: dict[str, list[str]] = {}
    for name, p in found.items():
        if p.channel and p.channel != ANY_CHANNEL:
            channels.setdefault(p.channel, []).append(name)
    anywhere = [name for name, p in found.items() if p.channel == ANY_CHANNEL]
    if anywhere:
        for channel in ADDRESS_OF:
            channels.setdefault(channel, [])
        for names in channels.values():
            names.extend(anywhere)
    return channels


def platform_context(ctx: Context) -> Context | None:
    """The platform's context, for a place that stands outside the platform (its own root, as a business brought
    from another system is): staff set the providers up once, there. None inside the platform, or with no
    platform."""
    from siliconie.kernel import registry

    try:
        from siliconie.container.interface import api as containers
    except ImportError:  # pragma: no cover - installed without containers
        return None
    root = containers.root()
    if root is None:
        return None
    ref = registry.one("kernel.container_directory").resolve(root.id)
    if ref is None or ref.id in ctx.container.path:
        return None
    return replace(ctx, container=ref)


def chosen_routes(ctx: Context) -> dict[str, list[str]]:
    from siliconie.kernel.settings import explain

    if explain(ROUTES, ctx.container).source is None:
        there = platform_context(ctx)
        if there is not None:
            ctx = there
    value = ctx.settings(ROUTES)
    if not isinstance(value, Mapping):
        return {}
    return {str(k): [str(p) for p in v] for k, v in value.items() if isinstance(v, list)}


def route(ctx: Context, channel: str) -> list[str]:
    """The providers to try for a channel here, in order."""
    return rules.route(catalog().get(channel, []), chosen_routes(ctx).get(channel))


def address_kind(channel: str, names: list[str]) -> str:
    """Where a channel sends: the first provider's kind, or the channel's usual one."""
    found = providers()
    for name in names:
        kind = found[name].address if name in found else ""
        if kind:
            return kind
    return ADDRESS_OF.get(channel, "")


@dataclass(frozen=True)
class Handed:
    provider: str
    sent: Sent


def send(ctx: Context, channel: str, to: str, message: Outgoing, names: list[str] | None = None) -> Handed:
    """Send one message, trying each provider of the route in turn. Raises NotSetUp when none could send it,
    AddressGone when the address will never work, and the last failure when every provider failed."""
    found = providers()
    failure: Exception | None = None
    for name in route(ctx, channel) if names is None else names:
        provider = found.get(name)
        if provider is None:
            continue
        try:
            here = ctx
            if not provider.ready(here):
                # Not set up in this place: a place outside the platform uses the platform's setup.
                here = platform_context(ctx) or ctx
                if here is ctx or not provider.ready(here):
                    continue
            return Handed(name, provider.send(here, to, message) or Sent())
        except NotSetUp:
            continue
        except AddressGone:
            raise
        except Exception as exc:  # the next provider may do; the job retries if none does
            log.warning("the provider %s did not send a %s message: %s", name, channel, type(exc).__name__)
            failure = exc
    if failure is not None:
        raise failure
    raise NotSetUp()


def record(notification_id: Any, channel: str, handed: Handed) -> Dispatch:
    at = now()
    dispatch = Dispatch(id=new_id(), notification_id=notification_id, channel=channel, provider=handed.provider,
                        provider_id=(handed.sent.provider_id or "")[:200], created_at=at, changed_at=at)
    store().dispatches.add(dispatch)
    return dispatch


def receive(ctx: Context, incoming: Incoming) -> int:
    """A provider's delivery report, at ``/hooks/notifications.<provider>``."""
    name = incoming.name.partition(".")[2]
    provider = providers().get(name)
    if provider is None or not provider.receipts:
        raise NotFound()
    try:
        receipts = provider.receive(ctx, incoming)
    except NotSetUp:
        raise Forbidden() from None
    s = store()
    touched: dict[Any, set[str]] = {}
    for receipt in receipts:
        for dispatch in s.dispatches.find(name, receipt.provider_id):
            dispatch.status = DELIVERED if receipt.delivered else FAILED
            dispatch.detail = (receipt.detail or "")[:200]
            dispatch.changed_at = now()
            s.dispatches.save(dispatch)
            touched.setdefault(dispatch.notification_id, set()).add(dispatch.channel)
    for notification_id, channels in touched.items():
        n = s.notifications.get(notification_id)
        if n is None:
            continue
        for channel in channels:
            became = rules.outcome(s.dispatches.of_notification(n.id, channel))
            if became is not None:
                n.delivery[channel] = became
        s.notifications.save(n)
    return 200


def overview(ctx: Context) -> list[dict[str, Any]]:
    """Every channel, the providers that serve it, whether each is set up here, and the route used here."""
    found, chosen, out = providers(), chosen_routes(ctx), []
    for channel, names in sorted(catalog().items()):
        listed = []
        for name in names:
            p = found[name]
            try:
                ready = bool(p.ready(ctx))
            except Exception:  # a provider that cannot even tell is not ready
                ready = False
            listed.append({"name": name, "package": package_of(p), "label": str(p.label or name),
                           "channel": p.channel, "regions": list(p.regions), "receipts": p.receipts,
                           "ready": ready, "hook": f"notifications.{name}" if p.receipts else None})
        out.append({"channel": channel, "address": address_kind(channel, names), "providers": listed,
                    "chosen": chosen.get(channel), "route": rules.route(names, chosen.get(channel))})
    return out


def test(ctx: Context, channel: str, provider: str, person: Any, addresses: list[str]) -> dict[str, str]:
    """Send a test message to the caller's own address through one provider."""
    if provider not in catalog().get(channel, []):
        raise NotFound(code="provider_not_found")
    if not addresses:
        raise Invalid(fields={"channel": "no_address"})
    message = Outgoing(channel=channel, subject="Siliconie test", body="This is a test message from Siliconie.",
                       text="Siliconie: this is a test message.", data={"type": "notifications.test"})
    try:
        handed = send(ctx, channel, addresses[0], message, [provider])
    except NotSetUp:
        raise Invalid(fields={"provider": "not_set_up"}) from None
    except AddressGone:
        raise Invalid(fields={"channel": "no_address"}) from None
    return {"provider": handed.provider, "provider_id": handed.sent.provider_id}
