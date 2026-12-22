"""Offers: drafted, sent, and accepted or declined by the candidate (or recorded for them), until they expire."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .applications import application
from .events import OfferSent
from .ports import as_uuid, now, store, today

OPEN_OFFERS = (e.DRAFT, e.SENT)


def offer(ctx: Context, offer_id: Any, *, lock: bool = False) -> e.Offer:
    key = as_uuid(offer_id, "id") or new_id()
    found = (store().offers.locked if lock else store().offers.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_offer")
    return found


def _terms(x: e.Offer, given: dict[str, Any]) -> None:
    if "pay" in given:
        x.pay = rules.money(given["pay"], "pay")
        if x.pay is None:
            raise Rejected("pay", "required")
    if "currency" in given:
        x.currency = rules.currency(given["currency"])
    if "start_on" in given:
        x.start_on = given["start_on"]
    if "expires_on" in given:
        x.expires_on = given["expires_on"]
    if "terms" in given:
        x.terms = rules.text(given["terms"], "terms", 20000)
    if not x.currency:
        raise Rejected("currency", "required")
    if x.expires_on < today():
        raise Rejected("expires_on", "expires_in_the_past")


def make(ctx: Context, application_id: Any, given: dict[str, Any]) -> e.Offer:
    a = application(ctx, application_id, lock=True)
    if a.status != e.ACTIVE:
        raise Refused("application_closed")
    if any(x.status in OPEN_OFFERS for x in store().offers.of_application(a.id)):
        raise Refused("offer_open")
    for need in ("pay", "start_on", "expires_on"):
        if given.get(need) in (None, ""):
            raise Rejected(need, "required")
    o = store().openings.get(a.opening_id)
    x = e.Offer(id=new_id(), container_id=a.container_id, application_id=a.id, pay=rules.money(given["pay"], "pay"),
                currency=o.currency, start_on=given["start_on"], expires_on=given["expires_on"],
                created_by=ctx.actor.id, created_at=now())
    _terms(x, given)
    store().offers.add(x)
    return x


def change(ctx: Context, offer_id: Any, given: dict[str, Any]) -> e.Offer:
    x = offer(ctx, offer_id, lock=True)
    if x.status != e.DRAFT:
        raise Refused("offer_sent")
    _terms(x, given)
    store().offers.save(x)
    return x


def _live(x: e.Offer) -> e.Offer:
    if x.status == e.SENT and x.expires_on < today():
        x.status = e.EXPIRED
        store().offers.save(x)
    return x


def send(ctx: Context, offer_id: Any) -> e.Offer:
    x = offer(ctx, offer_id, lock=True)
    if x.status != e.DRAFT:
        raise Refused("offer_sent")
    if x.expires_on < today():
        raise Rejected("expires_on", "expires_in_the_past")
    x.status, x.sent_at = e.SENT, now()
    store().offers.save(x)
    a = store().applications.get(x.application_id)
    c = store().candidates.get(a.candidate_id)
    ctx.emit(OfferSent(offer=x.id, container=x.container_id, person=c.person_id))
    return x


def answer(ctx: Context, x: e.Offer, accept: bool, note: Any) -> e.Offer:
    if _live(x).status != e.SENT:
        raise Refused("offer_expired" if x.status == e.EXPIRED else "offer_not_sent")
    x.status, x.answered_at = (e.ACCEPTED if accept else e.DECLINED), now()
    x.answer_note = rules.text(note, "note", 2000)
    store().offers.save(x)
    return x


def answer_for(ctx: Context, offer_id: Any, accept: bool, note: Any) -> e.Offer:
    """Staff record the candidate's answer, given by phone or on paper."""
    return answer(ctx, offer(ctx, offer_id, lock=True), accept, note)


def answer_mine(ctx: Context, offer_id: Any, accept: bool, note: Any) -> e.Offer:
    x = store().offers.locked(as_uuid(offer_id, "id") or new_id())
    a = store().applications.get(x.application_id) if x else None
    c = store().candidates.get(a.candidate_id) if a else None
    if c is None or c.person_id != ctx.actor.id or x.status == e.DRAFT:
        raise Refused("no_such_offer")
    return answer(ctx, x, accept, note)


def withdraw(ctx: Context, offer_id: Any) -> e.Offer:
    x = offer(ctx, offer_id, lock=True)
    if x.status not in OPEN_OFFERS:
        raise Refused("offer_closed")
    x.status = e.WITHDRAWN
    store().offers.save(x)
    return x


def of_application(application_id: Any) -> list[e.Offer]:
    return [_live(x) for x in store().offers.of_application(application_id)]
