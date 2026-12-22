"""A place's hiring, for its HR people (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query
from siliconie.kernel.client import allowed

from ..application import applications as apps
from ..application import interviews, offers, openings
from ..application.ports import refusals, store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, OFFERS = "hiring.read", "hiring.manage", "hiring.offers"
PERMISSIONS = [READ, WRITE, OFFERS]


def given_of(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


# -- openings -------------------------------------------------------------------------------------------------------
@dataclass
class OpeningFilter(Page):
    status: str = ""


@query("hiring.opening.list", permission=READ, audiences=MANAGE)
def opening_list(ctx: Context, data: OpeningFilter) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().openings.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.OPENING_STATUSES else ""),
        data, lambda o: o)
    return {**out, "items": [shapes.opening(o, counts=True) for o in out["items"]]}


@query("hiring.opening.show", permission=READ, audiences=MANAGE)
def opening_show(ctx: Context, data: One) -> dict[str, Any]:
    """An opening with how many applications it has at each stage."""
    with refusals():
        return shapes.opening(openings.opening(ctx, data.id), counts=True)


@dataclass
class OpeningDetails:
    title: str | None = None
    position: UUID | None = None  # one of the place's positions, with positions
    description: str | None = None
    location: str | None = None
    employment_type: str | None = None  # full_time, part_time, contract, casual or intern
    headcount: int | None = None  # how many to hire: filled once that many are
    public: bool | None = None  # on the jobs page for anyone to apply
    closes_on: date | None = None
    stages: list[str] | None = None  # in order; default applied, screening, interview, offer
    criteria: list[Any] | None = None  # an interview scorecard, scored with scoring: weights add up to 100
    questions: list[str] | None = None  # asked of everyone applying
    hiring_manager: UUID | None = None  # told of new applications
    pay_min: str | None = None
    pay_max: str | None = None
    currency: str | None = None


@command("hiring.opening.create", permission=WRITE, audiences=MANAGE)
def opening_create(ctx: Context, data: OpeningDetails) -> dict[str, Any]:
    with refusals():
        return shapes.opening(openings.create(ctx, given_of(data)))


@dataclass(kw_only=True)
class UpdateOpening(OpeningDetails):
    id: UUID


@command("hiring.opening.update", permission=WRITE, audiences=MANAGE)
def opening_update(ctx: Context, data: UpdateOpening) -> dict[str, Any]:
    with refusals():
        return shapes.opening(openings.change(ctx, data.id, given_of(data)))


@dataclass
class Status:
    id: UUID
    status: str  # open, on_hold or closed


@command("hiring.opening.status", permission=WRITE, audiences=MANAGE)
def opening_status(ctx: Context, data: Status) -> dict[str, Any]:
    with refusals():
        return shapes.opening(openings.set_status(ctx, data.id, data.status), counts=True)


# -- candidates -----------------------------------------------------------------------------------------------------
@dataclass
class Search(Page):
    text: str = ""


@query("hiring.candidate.list", permission=READ, audiences=MANAGE)
def candidate_list(ctx: Context, data: Search) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().candidates.page(ctx.container.id, after, limit,
                                                                    text=data.text.strip()[:100]), data, lambda c: c)
    return {**out, "items": [shapes.candidate(c) for c in out["items"]]}


@query("hiring.candidate.show", permission=READ, audiences=MANAGE)
def candidate_show(ctx: Context, data: One) -> dict[str, Any]:
    """A candidate and every application they made here."""
    with refusals():
        c = apps.candidate(ctx, data.id)
    return {**shapes.candidate(c), "applications": shapes.applications(store().applications.of_candidates([c.id]))}


@dataclass
class CandidateDetails:
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str | None = None  # a referral, an agency, a job board...
    links: list[str] | None = None  # a CV, a portfolio, a profile
    note: str | None = None


@command("hiring.candidate.create", permission=WRITE, audiences=MANAGE)
def candidate_create(ctx: Context, data: CandidateDetails) -> dict[str, Any]:
    """A candidate, or the one already here with that email, brought up to date."""
    with refusals():
        return shapes.candidate(apps.add_candidate(ctx, {"name": data.name or "", **given_of(data)}))


@dataclass(kw_only=True)
class UpdateCandidate(CandidateDetails):
    id: UUID


@command("hiring.candidate.update", permission=WRITE, audiences=MANAGE)
def candidate_update(ctx: Context, data: UpdateCandidate) -> dict[str, Any]:
    with refusals():
        return shapes.candidate(apps.change_candidate(ctx, data.id, given_of(data)))


# -- applications ---------------------------------------------------------------------------------------------------
@dataclass
class ApplicationFilter:
    opening: UUID
    stage: str = ""
    status: str = ""


@query("hiring.application.list", permission=READ, audiences=MANAGE)
def application_list(ctx: Context, data: ApplicationFilter) -> dict[str, Any]:
    """An opening's applications, as a board: filter by stage, or by status (active by default)."""
    with refusals():
        o = openings.opening(ctx, data.opening)
    found = store().applications.of_opening(o.id, stage=data.stage,
                                            status=data.status if data.status in e.APPLICATION_STATUSES else "")
    return {"stages": o.stages, "items": shapes.applications(found)}


@query("hiring.application.show", permission=READ, audiences=MANAGE)
def application_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.application(apps.application(ctx, data.id), offers=allowed(ctx, OFFERS))


@dataclass
class Add:
    opening: UUID
    candidate: UUID
    answers: list[str] | None = None
    cover_note: str = ""


@command("hiring.application.add", permission=WRITE, audiences=MANAGE)
def application_add(ctx: Context, data: Add) -> dict[str, Any]:
    """Put a candidate forward for an opening, as when they applied by email or were sourced."""
    with refusals():
        a = apps.apply(ctx, openings.opening(ctx, data.opening), apps.candidate(ctx, data.candidate),
                       given_of(data), by_staff=True)
    return shapes.application(a, offers=False)


@dataclass
class Move:
    id: UUID
    stage: str
    note: str = ""


@command("hiring.application.move", permission=WRITE, audiences=MANAGE)
def application_move(ctx: Context, data: Move) -> dict[str, Any]:
    with refusals():
        return shapes.application(apps.move(ctx, data.id, data.stage, data.note), offers=allowed(ctx, OFFERS))


@dataclass
class Reason:
    id: UUID
    reason: str


@command("hiring.application.reject", permission=WRITE, audiences=MANAGE)
def application_reject(ctx: Context, data: Reason) -> dict[str, Any]:
    """Not taken forward. A candidate with an account is told; the reason stays here."""
    with refusals():
        return shapes.application(apps.reject(ctx, data.id, data.reason), offers=allowed(ctx, OFFERS))


@dataclass
class Hire:
    id: UUID
    note: str = ""


@command("hiring.application.hire", permission=OFFERS, audiences=MANAGE)
def application_hire(ctx: Context, data: Hire) -> dict[str, Any]:
    """Hired, once they accepted an offer. With employment, a candidate with an account is taken on in the opening's
    position, if you may hire: ``employed`` says whether they were."""
    with refusals():
        a, taken = apps.hire(ctx, data.id, data.note)
    return {**shapes.application(a, offers=True), "employed": taken}


# -- interviews -----------------------------------------------------------------------------------------------------
@dataclass
class Schedule:
    application: UUID
    starts_at: datetime
    interviewers: list[UUID]
    minutes: int = 60
    kind: str = "in_person"  # phone, video, in_person or test
    where: str = ""  # a room, an address or a call link


@command("hiring.interview.schedule", permission=WRITE, audiences=MANAGE)
def interview_schedule(ctx: Context, data: Schedule) -> dict[str, Any]:
    """Book an interview. With the opening's scorecard and scoring, its interviewers each score it on their own."""
    with refusals():
        return shapes.interview(interviews.schedule(ctx, data.application, given_of(data, ("application",))))


@command("hiring.interview.complete", permission=WRITE, audiences=MANAGE)
def interview_complete(ctx: Context, data: One) -> dict[str, Any]:
    """Held: its scorecard closes and the candidate's score is kept."""
    with refusals():
        return shapes.interview(interviews.complete(ctx, data.id))


@command("hiring.interview.cancel", permission=WRITE, audiences=MANAGE)
def interview_cancel(ctx: Context, data: Reason) -> dict[str, Any]:
    with refusals():
        return shapes.interview(interviews.cancel(ctx, data.id, data.reason))


# -- offers ---------------------------------------------------------------------------------------------------------
@dataclass
class OfferDetails:
    pay: str | None = None
    currency: str | None = None  # the opening's unless given
    start_on: date | None = None
    expires_on: date | None = None  # the last day they may accept
    terms: str | None = None


@dataclass(kw_only=True)
class MakeOffer(OfferDetails):
    application: UUID


@command("hiring.offer.create", permission=OFFERS, audiences=MANAGE)
def offer_create(ctx: Context, data: MakeOffer) -> dict[str, Any]:
    """A draft offer; one open offer per application."""
    with refusals():
        return shapes.offer(offers.make(ctx, data.application, given_of(data, ("application",))))


@dataclass(kw_only=True)
class ChangeOffer(OfferDetails):
    id: UUID


@command("hiring.offer.update", permission=OFFERS, audiences=MANAGE)
def offer_update(ctx: Context, data: ChangeOffer) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offers.change(ctx, data.id, given_of(data)))


@command("hiring.offer.send", permission=OFFERS, audiences=MANAGE)
def offer_send(ctx: Context, data: One) -> dict[str, Any]:
    """Send it. A candidate with an account is told and answers it themselves."""
    with refusals():
        return shapes.offer(offers.send(ctx, data.id))


@dataclass
class Answer:
    id: UUID
    accept: bool
    note: str = ""


@command("hiring.offer.answer", permission=OFFERS, audiences=MANAGE)
def offer_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    """Record the candidate's answer, given by phone or on paper."""
    with refusals():
        return shapes.offer(offers.answer_for(ctx, data.id, data.accept, data.note))


@command("hiring.offer.withdraw", permission=OFFERS, audiences=MANAGE)
def offer_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offers.withdraw(ctx, data.id))


OPERATIONS = [opening_list, opening_show, opening_create, opening_update, opening_status, candidate_list,
              candidate_show, candidate_create, candidate_update, application_list, application_show, application_add,
              application_move, application_reject, application_hire, interview_schedule, interview_complete,
              interview_cancel, offer_create, offer_update, offer_send, offer_answer, offer_withdraw]
