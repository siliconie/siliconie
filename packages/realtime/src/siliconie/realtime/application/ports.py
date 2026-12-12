"""What realtime needs from the outside: a channel layer to send through."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Contract, Mode, contract, registry


@contract
class Layer(Contract):
    """Sends to the groups live connections listen on: Django Channels' layer, or a stand-in in tests."""

    name = "realtime.layer"
    mode = Mode.ONE

    def send(self, group: str, message: dict[str, Any]) -> None:
        raise NotImplementedError


def layer() -> Layer:
    return registry.one("realtime.layer")
