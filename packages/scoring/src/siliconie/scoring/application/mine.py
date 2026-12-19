"""A scorer's own work: their scores and nobody else's."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import sheets
from .events import ScorerSubmitted
from .ports import now, store


def listed(ctx: Context, after: str | None, limit: int) -> list[e.Sheet]:
    return store().sheets.scored_by(ctx.container.id, ctx.actor.id, after, limit)


def get(ctx: Context, sheet_id: Any, *, lock: bool = False) -> tuple[e.Sheet, list[e.Entry], e.Scorer]:
    """A sheet the caller scores: while a draft, or for someone not named, there is no such sheet."""
    sheet = sheets.get(ctx, sheet_id, lock=lock)
    entries, scorers = sheets.parts(sheet)
    me = next((s for s in scorers if s.person_id == ctx.actor.id), None)
    if me is None or sheet.status == e.DRAFT:
        raise Refused("no_such_scoring_sheet")
    return sheet, entries, me


def _working(ctx: Context, sheet_id: Any, *statuses: str) -> tuple[e.Sheet, list[e.Entry], e.Scorer]:
    sheet, entries, me = get(ctx, sheet_id, lock=True)
    if sheet.status != e.OPEN:
        raise Refused("scoring_finished")
    if not me.counts:
        raise Refused("scoring_not_scorer")
    if me.status not in statuses:
        raise Refused("scoring_handed_in" if me.status == e.SUBMITTED else "scoring_not_handed_in")
    return sheet, entries, me


def save(ctx: Context, sheet_id: Any, marks: Any) -> tuple[e.Sheet, list[e.Entry], e.Scorer]:
    sheet, entries, me = _working(ctx, sheet_id, e.SCORING)
    me.marks = rules.marks(sheet, entries, me.marks, marks)
    store().scorers.save(me)
    return sheet, entries, me


def submit(ctx: Context, sheet_id: Any) -> tuple[e.Sheet, list[e.Entry], e.Scorer]:
    """Hand in every score at once."""
    sheet, entries, me = _working(ctx, sheet_id, e.SCORING)
    if rules.missing(sheet, entries, me):
        raise Refused("scoring_scores_missing")
    me.status, me.submitted_at = e.SUBMITTED, now()
    store().scorers.save(me)
    waiting = sum(1 for s in store().scorers.of(sheet.id) if s.status == e.SCORING)
    ctx.emit(ScorerSubmitted(sheet=sheet.id, container=sheet.container_id, subject_type=sheet.subject_type,
                             subject_id=sheet.subject_id, person=me.person_id, waiting=waiting))
    return sheet, entries, me


def take_back(ctx: Context, sheet_id: Any) -> tuple[e.Sheet, list[e.Entry], e.Scorer]:
    """To correct a mistake while the sheet is open; nobody has seen the scores."""
    sheet, entries, me = _working(ctx, sheet_id, e.SUBMITTED)
    me.status, me.submitted_at = e.SCORING, None
    store().scorers.save(me)
    return sheet, entries, me


def step_aside(ctx: Context, sheet_id: Any, reason: str) -> None:
    """Score nothing on this sheet, because of knowing somebody on it, say."""
    _, _, me = _working(ctx, sheet_id, e.SCORING, e.SUBMITTED)
    me.status, me.reason = e.ASIDE, rules.text(reason, "reason", 1000, required=True)
    store().scorers.save(me)
