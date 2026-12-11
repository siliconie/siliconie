"""Pay questions: PayLink takes the payment a form's pay question asks for, for the place that owns the form, and
tells form when it settles."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.form.interface import api as forms
from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments

PURPOSE = forms.PURPOSE


def collect(ctx: Context, *, response: UUID, amount: str, currency: str, method: str, account: str, network: str,
            payer: dict[str, str], return_url: str, description: str) -> dict[str, Any]:
    """Ask the person answering the form to pay, in the form's place (``ctx``)."""
    person = None if ctx.actor.anonymous or ctx.actor.system else ctx.actor.id
    p = payments.collect(ctx, amount, account, purpose=PURPOSE, reference=str(response), network=network,
                         method=method, currency=currency, description=description, person=person,
                         payer=payer or None, return_url=return_url)
    return {"payment": p["id"], "status": p["status"], "next_url": p.get("next_url") or "",
            "detail": p.get("detail") or ""}


def _settle(event: Any, paid: bool) -> None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return
    try:
        response = UUID(event.reference)
    except ValueError:
        return
    with system_context(event.container) as there:
        forms.payment_settled(there, response, event.payment, paid)


@on("payments.payment.succeeded")
def form_payment_succeeded(ctx: Context, event: Any) -> None:
    _settle(event, True)


@on("payments.payment.failed")
def form_payment_failed(ctx: Context, event: Any) -> None:
    _settle(event, False)


LISTENERS = [form_payment_succeeded, form_payment_failed]
