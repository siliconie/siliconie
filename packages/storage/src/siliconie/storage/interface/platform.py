"""The storage providers installed, for platform staff (the ``platform`` audience)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, command, query

from ..application import routing

PLATFORM = ["platform"]
PROVIDERS = "storage.provider.read"
TEST = "storage.provider.test"
PERMISSIONS = [PROVIDERS, TEST]


@query("storage.provider.list", permission=PROVIDERS, audiences=PLATFORM)
def providers(ctx: Context) -> dict[str, Any]:
    """Every storage provider installed, whether it is set up, and the order new files go to them (the setting
    ``storage.providers``)."""
    return routing.overview(ctx)


@dataclass
class Test:
    provider: str


@command("storage.provider.test", permission=TEST, audiences=PLATFORM)
def test(ctx: Context, data: Test) -> dict[str, Any]:
    """Keep a few bytes with one provider, read them back and remove them."""
    return routing.test(ctx, data.provider)


OPERATIONS = [providers, test]
