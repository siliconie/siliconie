"""Providers' callbacks come in at ``/hooks/payments.<provider>``."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Inbound, Incoming, plugin

from ..application import routing


@plugin("payments", default=True)
class Callbacks(Inbound):
    """Payment providers' answers, at ``/hooks/payments.<provider>``."""

    prefix = "payments"

    def receive(self, ctx: Any, incoming: Incoming) -> int:
        return routing.receive(ctx, incoming)
