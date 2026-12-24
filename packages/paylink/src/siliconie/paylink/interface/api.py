"""PayLink for other packages: ask others to pay for something your package owns, with Pay For Me.

    from siliconie.paylink.interface import api as paylink

    req = paylink.ask(there, person, "subscriptions.plan", str(plan.id), title=plan.name, amount=plan.price,
                      currency=plan.currency, message="Help me join")
    req["url"]  # the address to share; empty while paylink.pfm_public_url is not set

    @on("paylink.request.funded")
    def funded(ctx, event):
        if event.purpose == "subscriptions.plan": ...

    @on("paylink.request.closed")  # it expired or was called off; everyone is refunded
    def closed(ctx, event):
        if event.purpose == "subscriptions.plan": ...

``there`` is the place the money goes to, as the system. The request follows the place's Pay For Me settings; it
is refused with ``pay_for_me_off`` where they are off. Once funded, what it collected is the place's.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import links, pfm
from . import shapes


def ask(there: Context, person: UUID, purpose: str, reference: str, *, title: str, amount: Decimal | str,
        currency: str, message: str = "") -> dict[str, Any]:
    """Open a Pay For Me request for ``person``, for ``amount``. Answers its id, slug and address."""
    req = pfm.start_for(there, person, purpose, reference, title=title, amount=Decimal(str(amount)),
                        currency=currency, message=message)
    return shapes.request_summary(req, str(there.settings("paylink.pfm_public_url") or ""))


def bring_in(there: Context, title: str, *, amount: Any, currency: str = "TZS", description: str = "",
             active: bool = True, expires_at: datetime | None = None, created_at: datetime | None = None) -> str:
    """Keep a payment link another system made for the place in ``there`` (fixed with an amount, open without),
    dated as it was there. Answers its new slug."""
    return links.bring_in(there, title, amount=amount, currency=currency, description=description, active=active,
                          expires_at=expires_at, created_at=created_at).slug


def call_off(there: Context, slug: str, reason: str = "owner") -> bool:
    """Call off an open request of the place in ``there`` whose purpose is gone (everyone is refunded). Its package
    hears ``paylink.request.closed``. Answers False when it is not open."""
    return pfm.call_off(there, slug, reason)


def enabled(there: Context) -> bool:
    """Whether the place takes Pay For Me requests."""
    return pfm.policy(there).enabled
