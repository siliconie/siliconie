"""Paying through a link, from its public page.

The payer need not be signed in, unless the link says so. When the link has a form, the payer answers it first
and pays with that answer, which then belongs to the payment. The link is found by its slug, and the payment is
made in the link's place, as the system: the payments package asks the payer to confirm on their phone, with the
purpose ``paylink.payment`` and the link payment's id as its reference. When the payment succeeds or fails, the link
payment follows, and a success adds a use and its amount to the link.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.form.interface import api as forms
from siliconie.kernel import Conflict, Context, NotFound, Unauthenticated, new_id, on, registry
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import MOBILE_MONEY

from ..domain import rules
from ..domain.entities import FAILED, SUCCEEDED, Link, LinkPayment
from .ports import now, refusals, store

PURPOSE = "paylink.payment"
PAY = "paylink.public.pay"


def _entitled(there: Context) -> bool:
    """Whether the link's place may still use PayLink, as its licence says."""
    return all(judge.entitled(there, PAY) is not False for judge in registry.active("kernel.entitlements"))


def find(slug: str) -> Link:
    """A link anyone may see: it exists and its place may use PayLink."""
    link = store().links.by_slug((slug or "").strip().lower())
    if link is None:
        raise NotFound(code="payment_link_not_found")
    with system_context(link.container_id) as there:
        if not _entitled(there):
            raise NotFound(code="payment_link_not_found")
    return link


def _details(link: Link, response: UUID | None, person: UUID | None) -> UUID | None:
    """The payer's answer to the link's form: given, theirs when they are signed in, and not paid with before."""
    if link.form_id is None:
        return None
    if response is None:
        raise Conflict(code="payer_details_expected")
    with system_context(link.container_id):
        found = forms.response(link.form_id, response)
    if found is None or (person is not None and found["respondent"] not in (None, person)):
        raise Conflict(code="payer_details_not_found")
    if store().payments.by_response(response) is not None:
        raise Conflict(code="payer_details_used")
    return response


def methods(link: Link) -> list[str]:
    """How the link can be paid now, such as ``["mobile_money", "card"]``: what the place's providers take."""
    with system_context(link.container_id) as there:
        return payments.methods(there, link.currency)


def card_fields(link: Link) -> list[str]:
    """What a card payment through the link needs from the payer beyond an email and a name."""
    with system_context(link.container_id) as there:
        return payments.card_fields(there, link.currency, PURPOSE)


def pay(slug: str, phone: str, *, amount: Any = None, network: str = "", name: str = "", method: str = "",
        payer: dict[str, str] | None = None, return_url: str = "", person: UUID | None = None,
        response: UUID | None = None) -> tuple[LinkPayment, str]:
    """Pay through a link. Answers the payment and, for a card, the provider's page the payer pays on.
    ``phone`` is the number that pays mobile money, or for a card the payer's email or phone. ``person`` is the
    signed-in payer, if any; ``response`` their answer to the link's form."""
    link = find(slug)
    why = rules.payable(link, now())
    if why:
        raise Conflict(code=f"link_{why}")
    if link.sign_in and person is None:
        raise Unauthenticated(code="sign_in_to_pay")
    with refusals():
        total = rules.to_pay(link, amount)
    answer = _details(link, response, person)
    lp = LinkPayment(id=new_id(), container_id=link.container_id, link_id=link.id, amount=total,
                     currency=link.currency, payer_name=" ".join((name or "").split())[:100], payer_id=person,
                     response_id=answer, created_at=now())
    store().payments.add(lp)
    with system_context(link.container_id) as there:
        p = payments.collect(there, total, phone, purpose=PURPOSE, reference=str(lp.id), network=network,
                             currency=link.currency, description=link.title[:100],
                             method=method or MOBILE_MONEY, payer=payer, return_url=return_url)
    lp.payment_id = UUID(str(p["id"]))
    _follow(lp, p["status"], p.get("detail") or "")
    return lp, str(p.get("next_url") or "")


def status(slug: str, payment_id: UUID) -> LinkPayment:
    """A payment made through the link: anyone holding both may see how it went, nothing more."""
    link = find(slug)
    lp = store().payments.get(payment_id)
    if lp is None or lp.link_id != link.id:
        raise NotFound(code="link_payment_not_found")
    return lp


def _follow(lp: LinkPayment, status_: str, detail: str) -> None:
    if lp.status in (SUCCEEDED, FAILED):
        store().payments.save(lp)
        return
    lp.status = status_ if status_ in (SUCCEEDED, FAILED) else "sent"
    lp.detail = detail[:200] if lp.status == FAILED else ""
    if lp.status in (SUCCEEDED, FAILED):
        lp.settled_at = now()
    store().payments.save(lp)
    if lp.status == SUCCEEDED:
        store().links.counted(lp.link_id, str(lp.amount))


def _of(event: Any) -> LinkPayment | None:
    if event.purpose != PURPOSE or event.kind != "charge":
        return None
    try:
        return store().payments.get(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    lp = _of(event)
    if lp is not None:
        _follow(lp, SUCCEEDED, "")


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    lp = _of(event)
    if lp is not None:
        p = payments.payment(ctx, event.payment) if ctx.container.id == lp.container_id else None
        _follow(lp, FAILED, (p or {}).get("detail") or "")


LISTENERS = [payment_succeeded, payment_failed]
