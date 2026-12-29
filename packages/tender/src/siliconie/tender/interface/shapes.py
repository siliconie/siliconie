"""How tender's records are shown: to everyone, to a bidder, and to the buyer's staff. Staff see no bidder before the
opening and no price before the evaluation; bidders see no outcome before the end."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from siliconie.kernel import Context

from siliconie.approvals.interface import api as approvals
from siliconie.boq.interface import api as boq
from siliconie.container.interface import api as containers
from siliconie.credentials.interface import api as credentials
from siliconie.scoring.interface import api as scoring

from ..application import bidding, documents, evaluating, names, offers
from ..application.ports import AWARD, BID, closing_day, now, store
from ..domain import entities as e
from ..domain import rules


def _money(value: Any) -> str | None:
    return None if value is None else f"{value:.2f}"


def _plain(value: Any) -> str | None:
    """A number without trailing zeros."""
    if value is None:
        return None
    out = f"{value:f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


# -- everyone -------------------------------------------------------------------------------------------------------
def brief(t: e.Tender) -> dict[str, Any]:
    over = t.status == e.OPEN and not rules.takes_bids(t, now())  # its job has not run yet
    return {"id": t.id, "place": t.container_id, "title": t.title, "reference": t.reference, "category": t.category,
            "method": t.method, "visibility": t.visibility, "status": e.CLOSED if over else t.status,
            "closes_at": t.closes_at, "published_at": t.published_at}


def page(out: dict[str, Any]) -> dict[str, Any]:
    """A page of tenders for people elsewhere, with each buyer's name."""
    return containers.with_names(out, "place")


def _terms(ctx: Context, t: e.Tender) -> dict[str, Any]:
    kinds = {k["id"]: k["title"] for k in credentials.kinds(ctx)} if t.needs else {}
    return {"description": t.description, "questions_until": t.questions_until or t.closes_at,
            "needs": [{"kind": k, "title": kinds.get(k, "")} for k in t.needs], "criteria": t.criteria,
            "price_weight": _plain(t.price_weight), "pass_mark": _plain(t.pass_mark),
            "validity_days": t.validity_days, "security": t.security,
            "security_amount": _money(t.security_amount), "site_visit_at": t.site_visit_at, "site_visit": t.site_visit,
            "show_result": t.show_result}


def _question(q: e.Question) -> dict[str, Any]:
    return {"id": q.id, "text": q.text, "answer": q.answer, "asked_at": q.created_at, "answered_at": q.answered_at}


def _addendum(t: e.Tender, a: e.Addendum) -> dict[str, Any]:
    return {"number": a.number, "text": a.text, "closes_at": a.closes_at, "new_bill": a.new_bill,
            "documents": documents.links(t.container_id, a.documents), "created_at": a.created_at}


def outside(ctx: Context, t: e.Tender) -> dict[str, Any]:
    """What bidders and the public see: the bill without the buyer's own rates, and no word of other bids."""
    out = {**brief(t), **_terms(ctx, t), "place_name": containers.names([t.container_id]).get(t.container_id, ""),
           "status": _outside_status(t), "bill": boq.version(t.version_id, blank=True),
           "documents": documents.links(t.container_id, t.documents),
           "addenda": [_addendum(t, a) for a in store().addenda.of(t.id)],
           "questions": [_question(q) for q in store().questions.of(t.id, answered=True)],
           "reason": t.reason if t.status == e.CANCELLED else "", "result": None}
    if t.show_result and t.status == e.AWARDED:
        won = next((a for a in store().awards.of(t.id) if a.status in (e.GIVEN, e.ACCEPTED)), None)
        bid = store().bids.get(won.bid_id) if won else None
        if won and bid:
            out["result"] = {"winner": names.bidders([bid])[bid.id], "amount": f"{won.amount:.2f}",
                             "currency": won.currency}
    return out


def _outside_status(t: e.Tender) -> str:
    """How far the judging is stays inside."""
    shown = brief(t)["status"]
    return shown if shown in (e.OPEN, e.CANCELLED, e.AWARDED) else e.CLOSED


# -- the bidder -----------------------------------------------------------------------------------------------------
def _outcome(t: e.Tender, b: e.Bid) -> tuple[str, str]:
    """A bid's status and reason as its bidder may know them now."""
    over = t.status in (e.AWARDED, e.CANCELLED)
    if b.status == e.DISQUALIFIED and not over:
        return e.SUBMITTED, ""
    if b.status == e.DRAFT and not rules.takes_bids(t, now()) and t.status != e.CANCELLED:
        return e.MISSED, ""
    return b.status, b.reason


def own_brief(t: e.Tender, b: e.Bid) -> dict[str, Any]:
    status, _ = _outcome(t, b)
    return {"id": b.id, "tender": {**brief(t), "status": _outside_status(t)}, "status": status, "changed": b.changed,
            "submitted_at": b.submitted_at}


def own(ctx: Context, t: e.Tender, b: e.Bid, own_: bool) -> dict[str, Any]:
    """A bid for whoever made it, with what is still missing while it can change."""
    status, reason = _outcome(t, b)
    judged = t.status == e.AWARDED and b.rank is not None
    award = next((a for a in store().awards.of(t.id) if a.bid_id == b.id and a.status in (
        e.GIVEN, e.ACCEPTED, e.DECLINED)), None)
    return {**own_brief(t, b), "status": status, "reason": reason, "note": b.note, "security": b.security,
            "security_amount": _money(b.security_amount),
            "offer": boq.offer(offers.current(b)) if b.offer_id else None, "improve": b.improve or None,
            "documents": documents.links(documents.home(b.place_id), b.documents),
            "needs": bidding.needs(ctx, t, own_) if rules.takes_bids(t, now()) else None,
            "valid_until": _valid_until(t) if b.submitted_at else None,
            "rank": b.rank if judged else None, "score": _plain(b.score) if judged else None,
            "award": {"amount": f"{award.amount:.2f}", "currency": award.currency, "status": award.status}
            if award else None}


def _valid_until(t: e.Tender) -> Any:
    day = closing_day(t)
    return day + timedelta(days=t.validity_days) if day else None


# -- the buyer ------------------------------------------------------------------------------------------------------
def inside(ctx: Context, t: e.Tender) -> dict[str, Any]:
    invited = store().invitations.of(t.id)
    places, persons = containers.names(x.place_id for x in invited), names.people(x.person_id for x in invited)
    bids = evaluating.opened(t)
    waiting = store().bids.count(t.id, e.SUBMITTED) if t.opened_at is None else len(bids)
    awards = store().awards.of(t.id)
    sheet = scoring.show(ctx, t.sheet_id) if t.sheet_id else None
    return {**brief(t), **_terms(ctx, t), "bill": t.bill_id, "version": t.version_id,
            "notes": t.notes,
            "scorers_needed": t.scorers_needed, "documents": documents.links(t.container_id, t.documents),
            "addenda": [_addendum(t, a) for a in store().addenda.of(t.id)],
            "questions": [_question(q) for q in store().questions.of(t.id)],
            "invited": [{"place": x.place_id, "person": x.person_id, "name": places.get(x.place_id, "")
                         if x.place_id else persons.get(x.person_id, "")} for x in invited],
            "bids": waiting, "valid_until": _valid_until(t), "reason": t.reason, "created_at": t.created_at,
            "opened_at": t.opened_at, "evaluated_at": t.evaluated_at, "sheet": t.sheet_id,
            "scorers": [{k: s[k] for k in ("person", "status", "missing")} for s in sheet["scorers"]] if sheet else [],
            "awards": [_award(ctx, a) for a in awards]}


def _award(ctx: Context, a: e.Award) -> dict[str, Any]:
    asked = approvals.latest(ctx, AWARD, a.id)
    return {"id": a.id, "bid": a.bid_id, "amount": f"{a.amount:.2f}", "currency": a.currency, "note": a.note,
            "status": a.status, "approval": {"id": asked["id"], "status": asked["status"]} if asked else None,
            "created_at": a.created_at, "finished_at": a.finished_at}


def bids(t: e.Tender) -> list[dict[str, Any]]:
    """Every opened bid, the best first once they are ranked."""
    found = evaluating.opened(t)
    known, failed = names.bidders(found), evaluating.failed_specs(t, found)
    if t.evaluated_at is not None:
        found.sort(key=lambda b: (b.rank is None, b.rank or 0))
    return [_bid(t, b, known[b.id], failed.get(b.id, [])) for b in found]


def _bid(t: e.Tender, b: e.Bid, name: str, failed: list[dict[str, Any]]) -> dict[str, Any]:
    out = {"id": b.id, "bidder": {"place": b.place_id, "person": None if b.place_id else b.person_id, "name": name},
           "status": b.status, "reason": b.reason, "submitted_at": b.submitted_at, "failed_specs": failed}
    if t.evaluated_at is None:
        return out
    return {**out, "passed": b.passed, "rank": b.rank, "score": _plain(b.score),
            "total": f"{offers.total(b.offer_id):.2f}" if b.offer_id else None,
            "improved_total": f"{offers.total(b.improved_id):.2f}" if b.improved_id else None,
            "improve": b.improve or None}


def bid(ctx: Context, t: e.Tender, b: e.Bid) -> dict[str, Any]:
    out = _bid(t, b, names.bidders([b])[b.id], evaluating.failed_specs(t, [b]).get(b.id, []))
    return {**out, "note": b.note, "security": b.security,
            "security_amount": _money(b.security_amount),
            "documents": documents.links(documents.home(b.place_id), b.documents),
            "needs": credentials.held_by(ctx, t.needs, BID, b.id, closing_day(t)),
            "credentials": credentials.given(ctx, BID, b.id),
            "offer": boq.offer(b.offer_id) if t.evaluated_at else None}
