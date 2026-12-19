"""Telling bidders and the buyer's staff what happened, through notifications. Types start with ``tender.``, so people
can mute them. The buyer is never told that somebody bid."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.notifications.interface import api as notifications

from ..application import evaluating, people
from ..application.documents import home
from ..application.ports import AWARD, store, zone
from ..domain import entities as e


def _staff(tender: e.Tender, kind: str, title: str, body: str = "") -> None:
    with system_context(tender.container_id) as there:
        if who := people.staff(there, tender):
            notifications.notify(there, who, f"tender.{kind}", title % {"title": tender.title}, body=body,
                                 container=tender.container_id)


def _bidders(tender: e.Tender, bids: Iterable[e.Bid], kind: str, title: str, body: str = "") -> None:
    """Whoever bids, or acted for the place that does."""
    for bid in bids:
        if bid.person_id is not None:
            _person(tender, bid.person_id, home(bid.place_id), kind, title, body)


def _person(tender: e.Tender, person: UUID, place: UUID, kind: str, title: str, body: str = "") -> None:
    with system_context(place) as there:
        notifications.notify(there, [person], f"tender.{kind}", title % {"title": tender.title}, body=body,
                             container=place)


def _tender(event: Any) -> e.Tender:
    found = store().tenders.get(event.tender)
    assert found is not None  # published tenders are never deleted
    return found


def _deadline(tender: e.Tender) -> str:
    assert tender.closes_at is not None
    with system_context(tender.container_id) as there:
        return _("Bids close on %(time)s.") % {
            "time": date_format(tender.closes_at.astimezone(zone(there)), "j F Y, H:i")}


@on("tender.invitation.sent")
def invited(ctx: Context, event: Any) -> None:
    """The person, or everybody who may bid for the place."""
    tender, x = _tender(event), store().invitations.get(event.invitation)
    if x is None:
        return
    who = [x.person_id] if x.person_id is not None else []
    if x.place_id is not None:
        with system_context(x.place_id) as there:
            who = [p for p in containers.member_ids(x.place_id) if people.holds(there, p, people.BID)]
    for person in who:
        _person(tender, person, home(x.place_id), "invited", _("You are invited to bid: %(title)s"), _deadline(tender))


@on("tender.tender.amended")
def amended(ctx: Context, event: Any) -> None:
    tender = _tender(event)
    bids = store().bids.of(tender.id, e.DRAFT, e.SUBMITTED)
    again = [b for b in bids if b.changed and b.status == e.DRAFT]
    _bidders(tender, again, "amended", _("Submit your bid again: %(title)s"),
             _("What is to be priced has changed.") + " " + _deadline(tender))
    _bidders(tender, [b for b in bids if b not in again], "amended", _("There is an addendum: %(title)s"),
             _deadline(tender))


@on("tender.tender.closing")
def closing(ctx: Context, event: Any) -> None:
    tender = _tender(event)
    _bidders(tender, store().bids.of(tender.id, e.DRAFT), "closing",
             _("Your bid is not submitted yet: %(title)s"), _deadline(tender))


@on("tender.tender.closed")
def closed(ctx: Context, event: Any) -> None:
    tender = _tender(event)
    _staff(tender, "closed", _("Bids can be opened: %(title)s"))


@on("tender.tender.cancelled")
def cancelled(ctx: Context, event: Any) -> None:
    tender = _tender(event)
    bids = store().bids.of(tender.id, e.DRAFT, e.SUBMITTED, e.DISQUALIFIED, e.WON, e.LOST)
    _bidders(tender, bids, "cancelled", _("Cancelled: %(title)s"), tender.reason)


@on("tender.question.asked")
def asked(ctx: Context, event: Any) -> None:
    found = store().questions.get(event.question)
    _staff(_tender(event), "question", _("A bidder asks: %(title)s"), found.text[:500] if found else "")


@on("tender.question.answered")
def answered(ctx: Context, event: Any) -> None:
    tender, found = _tender(event), store().questions.get(event.question)
    if found is None:
        return
    bids = store().bids.of(tender.id, e.DRAFT, e.SUBMITTED)
    _bidders(tender, bids, "answer", _("A question was answered: %(title)s"), found.answer[:500])
    if found.person_id is not None and all(b.person_id != found.person_id for b in bids):
        _person(tender, found.person_id, home(found.place_id), "answer", _("Your question was answered: %(title)s"),
                found.answer[:500])


@on("tender.bid.improve_asked")
def improve_asked(ctx: Context, event: Any) -> None:
    bid = store().bids.get(event.bid)
    if bid is not None and bid.improve:
        _bidders(_tender(event), [bid], "improve", _("You are asked for a better price: %(title)s"), bid.improve)


@on("tender.bid.improved")
def improved(ctx: Context, event: Any) -> None:
    _staff(_tender(event), "improved", _("A bidder lowered their price: %(title)s"))


@on("tender.award.given")
def given(ctx: Context, event: Any) -> None:
    tender, award = _tender(event), store().awards.get(event.award)
    if award is None or award.status not in (e.GIVEN, e.ACCEPTED):
        return
    _bidders(tender, store().bids.of(tender.id, e.WON), "won", _("You won: %(title)s"), _("Accept or decline it."))
    _bidders(tender, store().bids.of(tender.id, e.LOST), "lost", _("Another bid was chosen: %(title)s"))
    for bid in store().bids.of(tender.id, e.DISQUALIFIED):
        _bidders(tender, [bid], "lost", _("Your bid was not considered: %(title)s"), bid.reason)


@on("tender.award.accepted")
def accepted(ctx: Context, event: Any) -> None:
    _staff(_tender(event), "accepted", _("The award was accepted: %(title)s"))


@on("tender.award.declined")
def declined(ctx: Context, event: Any) -> None:
    tender, award = _tender(event), store().awards.get(event.award)
    bid = store().bids.get(award.bid_id) if award else None
    _staff(tender, "declined", _("The award was declined: %(title)s"), bid.reason if bid else "")


@on("tender.award.lapsed")
def lapsed(ctx: Context, event: Any) -> None:
    tender, award = _tender(event), store().awards.get(event.award)
    bid = store().bids.get(award.bid_id) if award else None
    if bid is not None:
        _bidders(tender, [bid], "lapsed", _("The award was taken back: %(title)s"), bid.reason)


@on("approvals.request.finished")
def taken_back(ctx: Context, event: Any) -> None:
    """Whoever asked for approval took the request back in approvals, which tells packages only by this event."""
    if event.subject_type == AWARD and event.status == "withdrawn":
        evaluating.not_given(UUID(event.subject_id), e.TAKEN_BACK)


LISTENERS = [invited, amended, closing, closed, cancelled, asked, answered, improve_asked, improved, given,
             accepted, declined, lapsed, taken_back]
