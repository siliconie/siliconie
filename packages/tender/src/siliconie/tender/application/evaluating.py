"""The buyer's side after the deadline: opening the bids, judging them, seeing the prices, and awarding."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint
from siliconie.boq.interface import api as boq
from siliconie.credentials.interface import api as credentials
from siliconie.scoring.interface import api as scoring

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import offers, people, tenders
from .events import AwardGiven, AwardLapsed, ImproveAsked
from .ports import AWARD, BID, TENDER, as_uuid, now, store


def bid_of(tender: e.Tender, bid_id: Any, *statuses: str) -> e.Bid:
    """One of an opened tender's bids, held."""
    found = store().bids.locked(as_uuid(bid_id, "no_such_tender_bid"))
    if found is None or found.tender_id != tender.id or tender.opened_at is None or \
            found.status in (e.DRAFT, e.MISSED, e.WITHDRAWN):
        raise Refused("no_such_tender_bid")
    if statuses and found.status not in statuses:
        raise Refused("tender_bid_is_out")
    return found


def opened(tender: e.Tender) -> list[e.Bid]:
    """The bids staff may see: none before the opening."""
    if tender.opened_at is None:
        return []
    return store().bids.of(tender.id, e.SUBMITTED, e.DISQUALIFIED, e.WON, e.LOST, e.DECLINED)


# -- opening and judging --------------------------------------------------------------------------------------------
def open_bids(ctx: Context, tender_id: Any, scorers: list[UUID]) -> e.Tender:
    """Show who bid, without prices, and let the scorers start. Only after the deadline."""
    tender = tenders.get(ctx, tender_id, e.OPEN, e.CLOSED, lock=True)
    if tender.status == e.OPEN:
        if rules.takes_bids(tender, now()):
            raise Refused("tender_still_open")
        tenders.close(ctx, tender)  # its job has not run yet
    bids = store().bids.of(tender.id, e.SUBMITTED)
    if not bids:
        raise Refused("tender_no_bids")
    people.impartial(ctx, bids)
    sheet = scoring.create(ctx, TENDER, tender.id, {
        "title": tender.title, "criteria": rules.all_criteria(tender), "needed": tender.scorers_needed,
        "pass_mark": tender.pass_mark})["id"]
    for bid, name in zip(bids, _labels(bids)):
        bid.entry_id = scoring.add_entry(ctx, TENDER, sheet, name, subject_id=bid.id)
        store().bids.save(bid)
    for person in dict.fromkeys(scorers):
        _add_scorer(ctx, sheet, person, bids)
    scoring.open_sheet(ctx, TENDER, sheet)
    tender.status, tender.sheet_id = e.OPENED, sheet
    tender.opened_at, tender.opened_by = now(), ctx.actor.id
    store().tenders.save(tender)
    return tender


def _labels(bids: list[e.Bid]) -> list[str]:
    from .names import bidders

    known = bidders(bids)
    return [known[b.id] or f"Bid {n}" for n, b in enumerate(bids, start=1)]


def _add_scorer(ctx: Context, sheet: UUID, person: UUID, bids: list[e.Bid]) -> None:
    if people.sides_with(person, bids):
        raise Rejected("scorers", "tender_scorer_bids")
    scoring.add_scorer(ctx, TENDER, sheet, person)


def add_scorer(ctx: Context, tender_id: Any, person: UUID) -> e.Tender:
    tender = tenders.get(ctx, tender_id, e.OPENED, lock=True)
    _add_scorer(ctx, tender.sheet_id, person, opened(tender))
    return tender


def remove_scorer(ctx: Context, tender_id: Any, person: UUID, reason: str) -> e.Tender:
    tender = tenders.get(ctx, tender_id, e.OPENED, lock=True)
    scoring.remove_scorer(ctx, TENDER, tender.sheet_id, person, reason)
    return tender


def disqualify(ctx: Context, tender_id: Any, bid_id: Any, reason: str) -> e.Tender:
    """Leave a bid out, saying why, before anybody has seen a price."""
    tender = tenders.get(ctx, tender_id, e.OPENED, lock=True)
    bid = bid_of(tender, bid_id, e.SUBMITTED)
    people.impartial(ctx, opened(tender))
    bid.reason = rules.text(reason, "reason", 1000, required=True)
    scoring.exclude(ctx, TENDER, tender.sheet_id, bid.entry_id, bid.reason)
    bid.status = e.DISQUALIFIED
    store().bids.save(bid)
    return tender


def check(ctx: Context, tender_id: Any, bid_id: Any, record_id: Any, passed: bool, note: str) -> e.Tender:
    """Say whether a credential a bidder handed over is good."""
    tender = tenders.get(ctx, tender_id, e.OPENED, e.EVALUATED)
    bid = bid_of(tender, bid_id)
    credentials.check(ctx, record_id, passed, note, owner=BID, subject_id=bid.id)
    return tender


def evaluate(ctx: Context, tender_id: Any) -> e.Tender:
    """Once every score is in: put the prices beside them, rank the bids and show it all. Nothing is judged after."""
    tender = tenders.get(ctx, tender_id, e.OPENED, lock=True)
    bids = {str(b.id): b for b in store().bids.of(tender.id, e.SUBMITTED)}
    people.impartial(ctx, opened(tender))
    if tender.price_weight:
        for bid in bids.values():
            scoring.set_values(ctx, TENDER, tender.sheet_id, bid.entry_id,
                               {rules.PRICE: offers.total(offers.current(bid))})
    for row in scoring.close(ctx, TENDER, tender.sheet_id)["results"]:
        bid = bids[row["subject_id"]]
        bid.passed, bid.rank = row["passed"], row["rank"]
        bid.score = None if row["total"] is None else Decimal(row["total"])
        store().bids.save(bid)
    tender.status, tender.evaluated_at = e.EVALUATED, now()
    store().tenders.save(tender)
    return tender


def compare(ctx: Context, tender_id: Any) -> dict[str, Any]:
    """Every price side by side, as submitted. Only once the bids were judged."""
    tender = tenders.get(ctx, tender_id)
    if tender.evaluated_at is None:
        raise Refused("tender_not_evaluated")
    return boq.compare(tender.version_id, [b.offer_id for b in opened(tender)])


def failed_specs(tender: e.Tender, bids: list[e.Bid]) -> dict[UUID, list[dict[str, Any]]]:
    """Which items do not meet what was asked, by bid. Without prices."""
    if not bids:
        return {}
    by_offer = {b.offer_id: b.id for b in bids}
    return {by_offer[row["offer"]]: [{"line": c["line"], "specs": bad} for c in row["cells"]
                                     if (bad := [s for s in c["specs"] if s["ok"] is False])]
            for row in boq.compare(tender.version_id, list(by_offer))["offers"]}


def ask_to_improve(ctx: Context, tender_id: Any, bid_id: Any, note: str) -> e.Tender:
    """Ask one bidder for a better price. Only they can give it, and only a lower one."""
    tender = tenders.get(ctx, tender_id, e.EVALUATED, lock=True)
    bid = _passed(bid_of(tender, bid_id, e.SUBMITTED))
    people.impartial(ctx, opened(tender))
    bid.improve = rules.text(note, "note", 2000, required=True)
    store().bids.save(bid)
    ctx.emit(ImproveAsked(tender=tender.id, container=tender.container_id, bid=bid.id))
    return tender


def _passed(bid: e.Bid) -> e.Bid:
    if not bid.passed:
        raise Refused("tender_bid_did_not_pass")
    return bid


# -- awarding -------------------------------------------------------------------------------------------------------
def award(ctx: Context, tender_id: Any, bid_id: Any, note: str = "") -> e.Award:
    """Propose who wins. The place's approvals decide; where it needs none, it is given at once."""
    tender = tenders.get(ctx, tender_id, e.EVALUATED, lock=True)
    bid = _passed(bid_of(tender, bid_id, e.SUBMITTED))
    bids = opened(tender)
    people.impartial(ctx, bids)
    offer = boq.offer(offers.current(bid))
    made = e.Award(id=new_id(), tender_id=tender.id, container_id=tender.container_id, bid_id=bid.id,
                   offer_id=offer["id"], amount=Decimal(offer["total"]),
                   currency=boq.version(tender.version_id, blank=True)["currency"],
                   note=rules.text(note, "note", 2000, required=rules.choice_needs_reason(bid, bids)),
                   proposed_by=ctx.actor.id, created_at=now())
    store().awards.add(made)
    tender.status = e.AWARDING
    store().tenders.save(tender)
    bid.improve = ""
    store().bids.save(bid)
    approvals.ask(ctx, AWARD, made.id, made.note)
    return store().awards.get(made.id) or made


def take_back(ctx: Context, tender_id: Any, reason: str = "") -> e.Tender:
    """Withdraw an award: one nobody has approved yet, or, saying why, one the winner does not answer. That bid is
    then out, and another may be awarded."""
    tender = tenders.get(ctx, tender_id, e.AWARDING, e.AWARDED, lock=True)
    if tender.status == e.AWARDED:
        given = next((a for a in store().awards.of(tender.id) if a.status == e.GIVEN), None)
        if given is None:
            raise Refused("tender_award_accepted")
        bid = bid_of(tender, given.bid_id)
        fell_through(tender, bid, given, e.TAKEN_BACK, reason)
        ctx.emit(AwardLapsed(award=given.id, tender=tender.id, container=tender.container_id))
        return tender
    made = _proposed(tender)
    if made is not None:
        not_given(made.id, e.TAKEN_BACK)
        approvals.drop(ctx, AWARD, made.id)
    return store().tenders.get(tender.id) or tender


def fell_through(tender: e.Tender, bid: e.Bid, made: e.Award, status: str, reason: str) -> None:
    """The winner is not to have it after all: the others stand again. The tender and the bid are held."""
    bid.reason = rules.text(reason, "reason", 1000, required=True)
    bid.status, made.status, made.finished_at = e.DECLINED, status, now()
    store().bids.save(bid)
    store().awards.save(made)
    for other in store().bids.of(tender.id, e.LOST):
        other.status = e.SUBMITTED
        store().bids.save(other)
    tender.status, tender.finished_at = e.EVALUATED, None
    store().tenders.save(tender)


def _proposed(tender: e.Tender) -> e.Award | None:
    return next((a for a in store().awards.of(tender.id) if a.status == e.PROPOSED), None)


def not_given(award_id: UUID, status: str) -> None:
    """Refused, or taken back: somebody may be proposed again."""
    made = store().awards.get(award_id)
    if made is None:
        return
    tender = store().tenders.locked(made.tender_id)
    made = store().awards.get(award_id)
    if tender is None or made is None or made.status != e.PROPOSED:
        return
    made.status, made.finished_at = status, now()
    store().awards.save(made)
    if tender.status == e.AWARDING:
        tender.status = e.EVALUATED
        store().tenders.save(tender)


class AwardApproval(Subject):
    """An award, as approvals knows it."""

    type = AWARD
    label = "Tender awards"

    def describe(self, ctx: Context, subject_id: str) -> About | None:
        try:
            found = store().awards.get(UUID(subject_id))
        except ValueError:
            found = None
        if found is None or found.container_id != ctx.container.id or found.status != e.PROPOSED:
            return None
        tender = store().tenders.get(found.tender_id)
        assert tender is not None
        scorers = [s["person"]["id"] for s in scoring.show(ctx, tender.sheet_id)["scorers"]]
        return About(title=tender.title, amount=found.amount, currency=found.currency,
                     fingerprint=fingerprint(found.bid_id, found.offer_id, found.amount),
                     involved=tuple(p for p in (found.proposed_by, *scorers) if p is not None))

    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        made = store().awards.get(UUID(subject_id))
        assert made is not None
        tender = store().tenders.locked(made.tender_id)
        if tender is None or tender.status != e.AWARDING:
            raise Refused("tender_award_gone")
        made.status = e.GIVEN
        store().awards.save(made)
        for bid in store().bids.of(tender.id, e.SUBMITTED):
            bid.status = e.WON if bid.id == made.bid_id else e.LOST
            store().bids.save(bid)
        tender.status, tender.finished_at = e.AWARDED, now()
        store().tenders.save(tender)
        ctx.emit(AwardGiven(award=made.id, tender=tender.id, container=tender.container_id))

    def rejected(self, ctx: Context, subject_id: str, request: Any) -> None:
        not_given(UUID(subject_id), e.REFUSED)
