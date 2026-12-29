"""The bidder's side. ``own`` says who bids: the caller as themself, or the place they act for."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.boq.interface import api as boq
from siliconie.credentials.interface import api as credentials

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import documents, evaluating, offers, people
from .events import AwardAccepted, AwardDeclined, BidImproved, QuestionAsked
from .ports import BID, as_uuid, closing_day, now, store


def _who(ctx: Context, own: bool) -> tuple[UUID | None, UUID | None]:
    """The bidder: a place, or a person."""
    return (None, ctx.actor.id) if own else (ctx.container.id, None)


# -- looking --------------------------------------------------------------------------------------------------------
def public(tender_id: Any) -> e.Tender:
    """A published tender that everyone may see."""
    found = store().tenders.get(as_uuid(tender_id, "no_such_tender"))
    if found is None or found.status == e.DRAFT or found.visibility != e.PUBLIC:
        raise Refused("no_such_tender")
    return found


def visible(ctx: Context, tender_id: Any, own: bool, *, lock: bool = False) -> e.Tender:
    """A published tender the bidder may see: public, or they are invited."""
    key = as_uuid(tender_id, "no_such_tender")
    found = store().tenders.locked(key) if lock else store().tenders.get(key)
    if found is None or found.status == e.DRAFT or (
            found.visibility != e.PUBLIC and store().invitations.find(found.id, *_who(ctx, own)) is None):
        raise Refused("no_such_tender")
    return found


def invited(ctx: Context, own: bool, after: str | None, limit: int) -> list[e.Tender]:
    return store().tenders.open_to(now(), *_who(ctx, own), after, limit)


def ask(ctx: Context, tender_id: Any, text: str, own: bool) -> e.Question:
    """Ask the buyer. Nobody is told who asked."""
    tender = visible(ctx, tender_id, own)
    if not rules.takes_bids(tender, ctx.now) or (tender.questions_until and ctx.now >= tender.questions_until):
        raise Refused("tender_questions_over")
    question = e.Question(id=new_id(), tender_id=tender.id, person_id=ctx.actor.id,
                          place_id=None if own else ctx.container.id,
                          text=rules.text(text, "text", 4000, required=True), created_at=now())
    store().questions.add(question)
    ctx.emit(QuestionAsked(tender=tender.id, container=tender.container_id, question=question.id))
    return question


# -- one's bid ------------------------------------------------------------------------------------------------------
def get(ctx: Context, bid_id: Any, own: bool) -> tuple[e.Tender, e.Bid]:
    bid = store().bids.get(as_uuid(bid_id, "no_such_tender_bid"))
    place, person = _who(ctx, own)
    if bid is None or bid.place_id != place or (own and bid.person_id != person):
        raise Refused("no_such_tender_bid")
    tender = store().tenders.get(bid.tender_id)
    assert tender is not None
    return tender, bid


def _held(ctx: Context, bid_id: Any, own: bool) -> tuple[e.Tender, e.Bid]:
    """Both held, the tender first."""
    tender, bid = get(ctx, bid_id, own)
    tender, bid = store().tenders.locked(tender.id), store().bids.locked(bid.id)
    assert tender is not None and bid is not None
    return tender, bid


def _before_the_deadline(ctx: Context, bid_id: Any, own: bool, *statuses: str) -> tuple[e.Tender, e.Bid]:
    """``ctx.now`` is when the request arrived: waiting for others does not make it late."""
    tender, bid = _held(ctx, bid_id, own)
    if not rules.takes_bids(tender, ctx.now):
        raise Refused("tender_closed_to_bids")
    if bid.status not in statuses:
        raise Refused("tender_bid_submitted" if bid.status == e.SUBMITTED else "tender_bid_not_submitted"
                      if bid.status == e.DRAFT else "tender_bid_is_out")
    return tender, bid


def listed(ctx: Context, own: bool, after: str | None, limit: int) -> list[e.Bid]:
    return store().bids.page(*_who(ctx, own), after, limit)


def start(ctx: Context, tender_id: Any, own: bool) -> tuple[e.Tender, e.Bid]:
    tender = visible(ctx, tender_id, own, lock=True)
    if not rules.takes_bids(tender, ctx.now):
        raise Refused("tender_closed_to_bids")
    place, person = _who(ctx, own)
    people.may_bid(ctx, tender, place)
    if store().bids.live(tender.id, place, person) is not None:
        raise Refused("tender_bid_exists")
    bid = e.Bid(id=new_id(), tender_id=tender.id, person_id=ctx.actor.id, place_id=place, created_at=now())
    bid.offer_id = boq.offer_start(tender.version_id, BID, bid.id)["id"]
    if not store().bids.add(bid):
        raise Refused("tender_bid_exists")
    return tender, bid


def save(ctx: Context, bid_id: Any, given: dict[str, Any], own: bool) -> tuple[e.Tender, e.Bid]:
    """Keep rates (all of them at once), a note, the bid security, and documents."""
    tender, bid = _before_the_deadline(ctx, bid_id, own, e.DRAFT)
    if "lines" in given:
        boq.offer_set(bid.offer_id, given["lines"])
    for name, most in (("note", 4000), ("security", 1000)):
        if name in given:
            setattr(bid, name, rules.text(given[name], name, most))
    if "security_amount" in given:
        bid.security_amount = rules.money(given["security_amount"], "security_amount")
    if "documents" in given:
        bid.documents = documents.keep(ctx, documents.home(bid.place_id), BID, bid.documents, given["documents"])
    store().bids.save(bid)
    return tender, bid


def needs(ctx: Context, tender: e.Tender, own: bool) -> list[dict[str, Any]]:
    """The credentials it needs, and how the bidder stands on its closing day."""
    return credentials.held(ctx, tender.needs, closing_day(tender), own=own) if tender.needs else []


def submit(ctx: Context, bid_id: Any, own: bool) -> tuple[e.Tender, e.Bid]:
    """Seal it: everything priced, with the credentials the tender needs."""
    tender, bid = _before_the_deadline(ctx, bid_id, own, e.DRAFT)
    people.may_bid(ctx, tender, bid.place_id)
    rules.security_given(tender, bid)
    found = needs(ctx, tender, own)
    if any(x["state"] != "valid" for x in found):
        raise Refused("tender_credentials_missing")
    if store().bids.count(tender.id, e.SUBMITTED) >= e.MAX_BIDS:
        raise Refused("tender_full")
    total = Decimal(boq.offer_submit(bid.offer_id)["total"])
    if total <= 0:
        raise Refused("tender_bid_is_free")
    if total > e.MOST_TOTAL:
        raise Refused("tender_bid_too_large")
    credentials.give(ctx, [x["record"] for x in found], to=tender.container_id, owner=BID, subject_id=bid.id, own=own)
    bid.status, bid.submitted_at, bid.changed, bid.person_id = e.SUBMITTED, ctx.now, False, ctx.actor.id
    store().bids.save(bid)
    return tender, bid


def reopen(ctx: Context, bid_id: Any, own: bool) -> tuple[e.Tender, e.Bid]:
    """Take a submitted bid back to change it. It must be submitted again before the deadline."""
    tender, bid = _before_the_deadline(ctx, bid_id, own, e.SUBMITTED)
    offers.back_to_draft(tender, bid)
    return tender, bid


def withdraw(ctx: Context, bid_id: Any, own: bool) -> None:
    """Not bid after all. The buyer is never told there was a bid."""
    tender, bid = _before_the_deadline(ctx, bid_id, own, e.DRAFT, e.SUBMITTED)
    if bid.status == e.SUBMITTED:
        offers.back_to_draft(tender, bid)
    boq.offer_remove(bid.offer_id)
    documents.drop(documents.home(bid.place_id), bid.documents)
    bid.status, bid.offer_id, bid.documents = e.WITHDRAWN, None, []
    store().bids.save(bid)


# -- after the evaluation -------------------------------------------------------------------------------------------
def improve(ctx: Context, bid_id: Any, lines: list[dict[str, Any]], note: str, own: bool) -> tuple[e.Tender, e.Bid]:
    """Give the lower rates the buyer asked for. The bid as it was judged stays."""
    tender, bid = _held(ctx, bid_id, own)
    if tender.status != e.EVALUATED or bid.status != e.SUBMITTED or not bid.improve:
        raise Refused("tender_improvement_not_asked")
    before = offers.total(offers.current(bid))
    made = boq.offer_revise(offers.current(bid), lines, note)
    if not 0 < Decimal(made["total"]) < before:
        raise Rejected("lines", "tender_not_lower")
    bid.improved_id, bid.improve = made["id"], ""
    store().bids.save(bid)
    ctx.emit(BidImproved(tender=tender.id, container=tender.container_id, bid=bid.id))
    return tender, bid


def answer(ctx: Context, bid_id: Any, accept: bool, reason: str, own: bool) -> tuple[e.Tender, e.Bid]:
    """Accept what was awarded, or decline it, saying why: then the buyer may award another."""
    tender, bid = _held(ctx, bid_id, own)
    made = next((a for a in store().awards.of(tender.id) if a.status == e.GIVEN and a.bid_id == bid.id), None)
    if made is None or tender.status != e.AWARDED:
        raise Refused("tender_nothing_to_accept")
    if accept:
        made.status, made.finished_at = e.ACCEPTED, now()
        store().awards.save(made)
        assert tender.bill_id and tender.version_id
        ctx.emit(AwardAccepted(award=made.id, tender=tender.id, container=tender.container_id, place=bid.place_id,
                               person=bid.person_id, bill=tender.bill_id, version=tender.version_id,
                               offer=made.offer_id, amount=made.amount, currency=made.currency))
    else:
        evaluating.fell_through(tender, bid, made, e.DECLINED, reason)
        ctx.emit(AwardDeclined(award=made.id, tender=tender.id, container=tender.container_id))
    return tender, bid
