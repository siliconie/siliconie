"""Form's ports: the storage contract, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry

from ..domain.errors import Blocked, Rejected
from ..domain.repositories import Forms, Responses, Versions


@contract
class Store(Contract):
    """Where forms keep their records."""

    name = "form.store"
    mode = Mode.ONE

    forms: Forms
    versions: Versions
    responses: Responses


@contract
class Collector(Contract):
    """Takes the payment a pay question asks for, for the place that owns the form. A package that moves money
    plugs it in and, when the payment settles, calls ``form.interface.api.payment_settled``. Without one, a form
    with a pay question cannot be published."""

    name = "form.collector"
    mode = Mode.FIRST

    def collect(self, ctx: Any, *, response: UUID, amount: str, currency: str, method: str, account: str,
                network: str, payer: dict[str, str], return_url: str, description: str) -> dict[str, Any]:
        """Ask for the payment, in the form's place (``ctx``), with the response's id as its reference. Answers
        ``{"payment": id, "status": "sent" | "succeeded" | "failed", "next_url": "…", "detail": "…"}``;
        ``next_url`` is where a card payer pays."""
        raise NotImplementedError

    def ask_others(self, ctx: Any, *, response: UUID, amount: str, currency: str, title: str, message: str
                   ) -> dict[str, Any]:
        """Instead of charging the person answering, open a Pay For Me request for the amount that others pay,
        in the form's place (``ctx``), as that person. Answers ``{"request": id, "slug": "…", "url": "…",
        "expires_at": …}``. When the request is funded, or closes without its goal, call
        ``payment_settled`` with the request's id."""
        raise NotImplementedError

    def methods(self, ctx: Any) -> set[str]:
        """The ways of paying the place (``ctx``) can take now, from ``mobile_money``, ``card`` and
        ``pay_for_me``. A form whose pay question offers any other cannot be published."""
        return {"mobile_money", "card", "pay_for_me"}


def collector() -> Collector | None:
    return next(iter(registry.active("form.collector")), None)


def store() -> Store:
    return registry.one("form.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields=exc.fields) from None
    except Blocked as exc:
        raise Conflict(exc.message or None, code=exc.code) from None
