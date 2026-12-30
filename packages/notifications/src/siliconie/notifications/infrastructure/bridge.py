"""How the rest of the platform reaches the providers: the kernel's delivery (sign-in codes, account warnings)
is routed through them, and their delivery reports come in at ``/hooks/notifications.<provider>``."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Inbound, Incoming, plugin
from siliconie.kernel.delivery import DeliveryChannel, Message
from siliconie.kernel.isolation import system_context

from ..application import routing, sending
from ..domain.entities import DEVICE


@plugin("notifications", default=True)
class Providers(DeliveryChannel):
    """Sends the kernel's messages through the providers installed, for the channels they serve. Asked before
    the kernel's own email, so one set of providers sends everything."""

    preferred = True

    @property
    def channels(self) -> frozenset[str]:  # type: ignore[override]
        return frozenset(c for c, names in routing.catalog().items()
                         if names and routing.address_kind(c, names) != DEVICE)

    def send(self, message: Message) -> None:
        with system_context(message.container) as ctx:
            self.send_in(ctx, message)

    def send_in(self, ctx: Any, message: Message) -> None:
        sending.relay(ctx, message.channel, message.to, message.subject, message.body,
                      html=getattr(message, "html", ""))


@plugin("notifications", default=True)
class Receipts(Inbound):
    """Delivery reports from providers, at ``/hooks/notifications.<provider>``."""

    prefix = "notifications"

    def receive(self, ctx: Any, incoming: Incoming) -> int:
        return routing.receive(ctx, incoming)
