"""The payment providers installed, for platform staff (the ``platform`` audience)."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, query

from ..application import routing

PLATFORM = ["platform"]
PROVIDERS = "payments.provider.read"
PERMISSIONS = [PROVIDERS]


@query("payments.provider.list", permission=PROVIDERS, audiences=PLATFORM)
def providers(ctx: Context) -> dict[str, Any]:
    """Every payment provider installed, what it takes, whether it is set up, and the order payments go to them
    (the setting ``payments.providers``)."""
    return routing.overview(ctx)


OPERATIONS = [providers]
