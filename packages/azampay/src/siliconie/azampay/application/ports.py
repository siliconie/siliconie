"""What AzamPay's use cases need from outside: a way to send AzamPay an authorised request. The infrastructure
layer implements it."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Contract, Mode, contract, registry

from ..domain.rules import Account


@contract
class Api(Contract):
    """Sends one authorised request to AzamPay with an account, and answers the status and the JSON that came
    back. Raises ``Unreachable`` when AzamPay could not be asked."""

    name = "azampay.api"
    mode = Mode.ONE

    def call(self, account: Account, method: str, url: str, body: Any = None) -> tuple[int, Any]:
        raise NotImplementedError


class Unreachable(Exception):
    """AzamPay could not be asked, or would not give a token."""


def api() -> Api:
    return registry.one("azampay.api")
