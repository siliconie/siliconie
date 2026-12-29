"""Tenders for the buyer's staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import documents, evaluating, tenders
from ..application.ports import TENDER, refusals
from . import shapes

MANAGE = ["manage"]
READ, WRITE, EVALUATE, AWARD = "tender.read", "tender.manage", "tender.evaluate", "tender.award"
PERMISSIONS = [READ, WRITE, EVALUATE, AWARD]


def _again(ctx: Context, tender_id: UUID) -> dict[str, Any]:
    return shapes.inside(ctx, tenders.get(ctx, tender_id))


@dataclass
class One:
    id: UUID


@dataclass
class WithReason:
    id: UUID
    reason: str


# -- writing one ----------------------------------------------------------------------------------------------------
@dataclass
class Filter(Page):
    status: str = ""


@query("tender.tender.list", permission=READ, audiences=MANAGE)
def tender_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: tenders.listed(ctx, data.status, after, limit), data, shapes.brief)


@query("tender.tender.show", permission=READ, audiences=MANAGE)
def tender_show(ctx: Context, data: One) -> dict[str, Any]:
    """``bids`` is how many were submitted; who bid shows once they are opened."""
    with refusals():
        return _again(ctx, data.id)


@dataclass
class CreateTender:
    title: str
    reference: str = ""
    description: str = ""
    category: str = "works"  # works, goods, services or consulting
    visibility: str = "public"  # public, or invited: only those invited see it
    currency: str = "TZS"
    method: str = ""  # see tender.tender.update
    notes: str = ""  # the staff's own; never shown outside


@command("tender.tender.create", permission=WRITE, audiences=MANAGE)
def tender_create(ctx: Context, data: CreateTender) -> dict[str, Any]:
    """Start a draft, with an empty ``bill`` to fill in with boq."""
    given = {f.name: getattr(data, f.name) for f in fields(data) if f.name != "currency"}
    with refusals():
        return shapes.inside(ctx, tenders.create(ctx, given, currency=data.currency))


@dataclass
class UpdateTender:
    id: UUID
    title: str | None = None
    reference: str | None = None
    description: str | None = None
    category: str | None = None
    visibility: str | None = None
    method: str | None = None  # open_national, open_international, restricted, quotation, single_source,
    # force_account or framework; told to bidders, and changes no rule. Empty text clears it
    closes_at: datetime | None = None
    questions_until: datetime | None = None  # the deadline unless said
    needs: list[UUID] | None = None  # the platform's kinds of credentials a bidder must hold
    criteria: list[Any] | None = None  # what people score: {"title", "weight", "guide", "max", "pass_mark"}
    price_weight: str | None = None  # with the criteria's weights it comes to 100
    pass_mark: str | None = None  # the least percentage of what people score; empty for none
    scorers_needed: int | None = None
    validity_days: int | None = None  # how long bids stand after the deadline
    security: str | None = None  # the bid security asked for: its form, who may issue it
    security_amount: str | None = None  # the least it must be, in the bill's currency; empty text clears it
    site_visit_at: datetime | None = None  # before the deadline
    no_site_visit: bool = False  # take the visit out
    site_visit: str | None = None  # where to meet, whom to ask
    notes: str | None = None  # the staff's own; never shown outside
    show_result: bool | None = None  # let everyone see who won, and for how much
    documents: list[UUID] | None = None  # every file it should have; those left out are deleted


@command("tender.tender.update", permission=WRITE, audiences=MANAGE)
def tender_update(ctx: Context, data: UpdateTender) -> dict[str, Any]:
    """Change a draft."""
    given = {f.name: v for f in fields(data) if f.name not in ("id", "no_site_visit")
             and (v := getattr(data, f.name)) is not None}
    if data.no_site_visit:
        given.update(site_visit_at=None, site_visit="")
    with refusals():
        return shapes.inside(ctx, tenders.change(ctx, data.id, given))


@dataclass
class Notes:
    id: UUID
    notes: str = ""


@command("tender.tender.note", permission=WRITE, audiences=MANAGE)
def tender_note(ctx: Context, data: Notes) -> dict[str, Any]:
    """Change the staff's own notes, at any time. Nobody outside sees them."""
    with refusals():
        return shapes.inside(ctx, tenders.note(ctx, data.id, data.notes))


@command("tender.tender.remove", permission=WRITE, audiences=MANAGE)
def tender_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete a draft."""
    with refusals():
        tenders.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@command("tender.file.start", permission=WRITE, audiences=MANAGE)
def file_start(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a document. Send the bytes to ``upload``, then name the file on the tender or an addendum."""
    with refusals():
        file, upload = documents.upload(ctx, ctx.container.id, TENDER, data.name, data.content_type, data.size)
    return {"file": file, "upload": upload}


@dataclass
class Invite:
    id: UUID
    place: UUID | None = None
    person: UUID | None = None


@command("tender.invitation.add", permission=WRITE, audiences=MANAGE)
def invitation_add(ctx: Context, data: Invite) -> dict[str, Any]:
    """Invite a place or a person. They are told once the tender is published."""
    with refusals():
        return shapes.inside(ctx, tenders.invite(ctx, data.id, place=data.place, person=data.person))


@command("tender.invitation.remove", permission=WRITE, audiences=MANAGE)
def invitation_remove(ctx: Context, data: Invite) -> dict[str, Any]:
    """Before it is published."""
    with refusals():
        return shapes.inside(ctx, tenders.uninvite(ctx, data.id, place=data.place, person=data.person))


# -- running it -----------------------------------------------------------------------------------------------------
@command("tender.tender.publish", permission=WRITE, audiences=MANAGE)
def tender_publish(ctx: Context, data: One) -> dict[str, Any]:
    """Freeze the bill and take bids until the deadline. Only the deadline closes it."""
    with refusals():
        return shapes.inside(ctx, tenders.publish(ctx, data.id))


@dataclass
class Amend:
    id: UUID
    text: str
    documents: list[UUID] = field(default_factory=list)
    closes_at: datetime | None = None  # later than now set
    new_bill: bool = False  # give bidders the bill as it is now; submitted bids go back to drafts
    site_visit_at: datetime | None = None  # when the visit moved; say so in the text


@command("tender.tender.amend", permission=WRITE, audiences=MANAGE)
def tender_amend(ctx: Context, data: Amend) -> dict[str, Any]:
    """Publish an addendum while bids are taken."""
    with refusals():
        tenders.amend(ctx, data.id, data.text, files=data.documents, closes_at=data.closes_at, new_bill=data.new_bill,
                      site_visit_at=data.site_visit_at)
        return _again(ctx, data.id)


@dataclass
class Answer:
    question: UUID
    answer: str


@command("tender.question.answer", permission=WRITE, audiences=MANAGE)
def question_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    """Answer for every bidder to see. Nobody is told who asked."""
    with refusals():
        return _again(ctx, tenders.answer(ctx, data.question, data.answer).tender_id)


@command("tender.tender.cancel", permission=WRITE, audiences=MANAGE)
def tender_cancel(ctx: Context, data: WithReason) -> dict[str, Any]:
    """Stop it, saying why, at any time until the winner has accepted. Bidders read the reason."""
    with refusals():
        return shapes.inside(ctx, tenders.cancel(ctx, data.id, data.reason))


# -- judging --------------------------------------------------------------------------------------------------------
@dataclass
class OpenBids:
    id: UUID
    scorers: list[UUID] = field(default_factory=list)  # who scores; they also need the permission to score


@command("tender.offer.open", permission=EVALUATE, audiences=MANAGE)
def offer_open(ctx: Context, data: OpenBids) -> dict[str, Any]:
    """After the deadline: show who bid, without prices, and let the scorers start."""
    with refusals():
        return shapes.inside(ctx, evaluating.open_bids(ctx, data.id, data.scorers))


@query("tender.offer.list", permission=READ, audiences=MANAGE)
def offer_list(ctx: Context, data: One) -> dict[str, Any]:
    """The opened bids. Prices and ranks show once they are evaluated."""
    with refusals():
        return {"items": shapes.bids(tenders.get(ctx, data.id))}


@dataclass
class OneBid:
    id: UUID  # the tender
    bid: UUID


@query("tender.offer.show", permission=READ, audiences=MANAGE)
def offer_show(ctx: Context, data: OneBid) -> dict[str, Any]:
    with refusals():
        tender = tenders.get(ctx, data.id)
        return shapes.bid(ctx, tender, evaluating.bid_of(tender, data.bid))


@dataclass
class AboutBid:
    id: UUID
    bid: UUID
    reason: str


@command("tender.offer.disqualify", permission=EVALUATE, audiences=MANAGE)
def offer_disqualify(ctx: Context, data: AboutBid) -> dict[str, Any]:
    """Leave a bid out, before prices show. The bidder reads the reason at the end."""
    with refusals():
        return shapes.inside(ctx, evaluating.disqualify(ctx, data.id, data.bid, data.reason))


@dataclass
class CheckCredential:
    id: UUID
    bid: UUID
    record: UUID
    passed: bool
    note: str = ""  # the bidder reads it; needed when it did not pass


@command("tender.offer.check", permission=EVALUATE, audiences=MANAGE)
def offer_check(ctx: Context, data: CheckCredential) -> dict[str, Any]:
    """Say whether a credential a bidder handed over is good."""
    with refusals():
        tender = evaluating.check(ctx, data.id, data.bid, data.record, data.passed, data.note)
        return shapes.bid(ctx, tender, evaluating.bid_of(tender, data.bid))


@dataclass
class AddScorer:
    id: UUID
    person: UUID


@command("tender.scorer.add", permission=EVALUATE, audiences=MANAGE)
def scorer_add(ctx: Context, data: AddScorer) -> dict[str, Any]:
    with refusals():
        return shapes.inside(ctx, evaluating.add_scorer(ctx, data.id, data.person))


@dataclass
class RemoveScorer:
    id: UUID
    person: UUID
    reason: str


@command("tender.scorer.remove", permission=EVALUATE, audiences=MANAGE)
def scorer_remove(ctx: Context, data: RemoveScorer) -> dict[str, Any]:
    with refusals():
        return shapes.inside(ctx, evaluating.remove_scorer(ctx, data.id, data.person, data.reason))


@command("tender.offer.evaluate", permission=EVALUATE, audiences=MANAGE)
def offer_evaluate(ctx: Context, data: One) -> dict[str, Any]:
    """Once every score is in: show the prices and the ranking. Nothing is judged after."""
    with refusals():
        return shapes.inside(ctx, evaluating.evaluate(ctx, data.id))


@query("tender.offer.compare", permission=READ, audiences=MANAGE)
def offer_compare(ctx: Context, data: One) -> dict[str, Any]:
    """Every price side by side, once the bids are evaluated."""
    with refusals():
        return evaluating.compare(ctx, data.id)


# -- awarding -------------------------------------------------------------------------------------------------------
@dataclass
class AskImprove:
    id: UUID
    bid: UUID
    note: str


@command("tender.offer.ask_improve", permission=AWARD, audiences=MANAGE)
def offer_ask_improve(ctx: Context, data: AskImprove) -> dict[str, Any]:
    """Ask one bidder for a better price. The ranking does not change."""
    with refusals():
        return shapes.inside(ctx, evaluating.ask_to_improve(ctx, data.id, data.bid, data.note))


@dataclass
class Propose:
    id: UUID
    bid: UUID
    note: str = ""  # why; needed for any but the single best


@command("tender.award.propose", permission=AWARD, audiences=MANAGE)
def award_propose(ctx: Context, data: Propose) -> dict[str, Any]:
    """Say who should win. It goes through the place's approvals; where it needs none, the award stands at once."""
    with refusals():
        evaluating.award(ctx, data.id, data.bid, data.note)
        return _again(ctx, data.id)


@dataclass
class TakeBack:
    id: UUID  # the tender
    reason: str = ""  # needed once it was given; the bidder reads it


@command("tender.award.take_back", permission=AWARD, audiences=MANAGE)
def award_take_back(ctx: Context, data: TakeBack) -> dict[str, Any]:
    """Withdraw an award that waits for approval, or one the winner has not accepted. Another may then be awarded."""
    with refusals():
        return shapes.inside(ctx, evaluating.take_back(ctx, data.id, data.reason))


OPERATIONS = [tender_list, tender_show, tender_create, tender_update, tender_note, tender_remove, file_start,
              invitation_add, invitation_remove, tender_publish, tender_amend, question_answer, tender_cancel,
              offer_open, offer_list, offer_show, offer_disqualify, offer_check, scorer_add, scorer_remove,
              offer_evaluate, offer_compare, offer_ask_improve, award_propose, award_take_back]
