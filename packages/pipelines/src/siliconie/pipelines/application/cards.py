"""Cards: putting them on a pipeline, moving them through its stages, and promoting them to another pipeline."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import boards
from .events import CardAssigned, CardCreated, CardMoved, CardPromoted
from .ports import as_uuid, now, store, subject_of


def get(ctx: Context, card_id: Any) -> e.Card:
    found = store().cards.get(as_uuid(card_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_card")
    return found


def _locked(ctx: Context, card_id: Any) -> e.Card:
    get(ctx, card_id)
    return store().cards.locked(as_uuid(card_id, "id"))


def about(ctx: Context, subject_type: Any, subject_id: Any) -> tuple[str, str]:
    kind, key = str(subject_type or "").strip(), str(subject_id or "").strip()
    if not kind and not key:
        return "", ""
    if not kind or not key or len(key) > 100:
        raise Rejected("subject_id" if kind else "subject_type", "required")
    if subject_of(kind).place(ctx, key) != ctx.container.id:
        raise Rejected("subject_id", "no_such_subject")
    return kind, key


def _apply(ctx: Context, c: e.Card, given: dict[str, Any]) -> None:
    if "title" in given:
        c.title = rules.text(given["title"], "title", 200, needed=True)
    if "amount" in given:
        c.amount = rules.amount(given["amount"])
    if "odds" in given:
        c.odds = rules.odds(given["odds"])
    if "close_on" in given:
        c.close_on = rules.day(given["close_on"])
    if "source" in given:
        c.source = rules.text(given["source"], "source", 60).lower()
    if "note" in given:
        c.note = str(given["note"] or "").strip()
        if len(c.note) > 10000:
            raise Rejected("note", "too_long")
    if "subject_type" in given or "subject_id" in given:
        c.subject_type, c.subject_id = about(ctx, given.get("subject_type", c.subject_type),
                                             given.get("subject_id", c.subject_id))


def _owner(ctx: Context, value: Any) -> UUID | None:
    who = as_uuid(value, "owner")
    if who is not None and not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("owner", "card_not_a_member")
    return who


def _first_open(pipeline: e.Pipeline) -> e.Stage:
    return next(s for s in store().stages.of(pipeline.id) if s.kind == e.OPEN)


def create(ctx: Context, pipeline_id: Any, given: dict[str, Any]) -> e.Card:
    p = boards.get(ctx, pipeline_id)
    if p.archived:
        raise Refused("pipeline_archived")
    if given.get("stage"):
        _, stage = boards.stage(ctx, given["stage"])
        if stage.pipeline_id != p.id or stage.kind != e.OPEN:
            raise Rejected("stage", "no_such_open_stage")
    else:
        stage = _first_open(p)
    at = now()
    c = e.Card(id=new_id(), container_id=ctx.container.id, pipeline_id=p.id, stage_id=stage.id, title="",
               owner_id=ctx.actor.id, created_by=ctx.actor.id, created_at=at, updated_at=at, entered_at=at)
    if "owner" in given:
        c.owner_id = _owner(ctx, given["owner"]) or ctx.actor.id
    _apply(ctx, c, {"title": "", **{k: v for k, v in given.items() if k not in ("stage", "owner")}})
    top = store().cards.edge_rank(stage.id, top=True)
    c.rank = rules.rank_between(None, top)
    store().cards.add(c)
    store().moves.add(e.Move(id=new_id(), card_id=c.id, from_stage_id=None, to_stage_id=stage.id, by=ctx.actor.id,
                             at=at))
    ctx.emit(CardCreated(card=c.id, container=c.container_id, pipeline=p.id, stage=stage.id,
                         subject_type=c.subject_type, subject_id=c.subject_id))
    if c.owner_id != ctx.actor.id:
        ctx.emit(CardAssigned(card=c.id, container=c.container_id, owner=c.owner_id, by=ctx.actor.id))
    return c


def change(ctx: Context, card_id: Any, given: dict[str, Any]) -> e.Card:
    c = _locked(ctx, card_id)
    rules.may_change(c)
    before = c.owner_id
    if "owner" in given:
        c.owner_id = _owner(ctx, given.pop("owner"))
    _apply(ctx, c, given)
    c.updated_at = now()
    store().cards.save(c)
    if c.owner_id != before and c.owner_id is not None:
        ctx.emit(CardAssigned(card=c.id, container=c.container_id, owner=c.owner_id, by=ctx.actor.id))
    return c


def move(ctx: Context, card_id: Any, stage_id: Any, *, after: Any = None, lost_reason: Any = "") -> e.Card:
    """Into a stage of its pipeline, just below ``after`` (a card there), else at the top. Into a lost stage says
    why; out of a won or lost one opens it again."""
    c = _locked(ctx, card_id)
    rules.may_change(c)
    p, stage = boards.stage(ctx, stage_id)
    if stage.pipeline_id != c.pipeline_id:
        raise Rejected("stage", "no_such_stage")
    neighbours = store().cards.of_stage(stage.id)
    above = next((x for x in neighbours if x.id == as_uuid(after, "after")), None) if after else None
    if after and above is None:
        raise Rejected("after", "no_such_card")
    if above is not None:
        below = next((x.rank for x in neighbours if x.rank > above.rank and x.id != c.id), None)
        c.rank = rules.rank_between(above.rank, below)
    else:
        top = next((x.rank for x in neighbours if x.id != c.id), None)
        c.rank = rules.rank_between(None, top)
    moved = stage.id != c.stage_id
    if moved:
        before = c.stage_id
        c.stage_id, c.status, c.entered_at = stage.id, stage.kind, now()
        c.closed_at = now() if stage.kind != e.OPEN else None
        c.lost_reason = rules.text(lost_reason, "lost_reason", 500) if stage.kind == e.LOST else ""
    c.updated_at = now()
    store().cards.save(c)
    if moved:
        store().moves.add(e.Move(id=new_id(), card_id=c.id, from_stage_id=before, to_stage_id=stage.id,
                                 by=ctx.actor.id, at=now()))
        ctx.emit(CardMoved(card=c.id, container=c.container_id, pipeline=c.pipeline_id, before=before,
                           stage=stage.id, status=c.status, amount=c.amount))
    return c


def promote(ctx: Context, card_id: Any, pipeline_id: Any, given: dict[str, Any]) -> tuple[e.Card, e.Card]:
    """Win it here and go on in another pipeline, about the same record: a lead becomes a deal, an applicant is
    onboarded. The new card starts in that pipeline's first open stage, or ``stage``."""
    c = _locked(ctx, card_id)
    rules.may_change(c)
    target = boards.get(ctx, pipeline_id)
    if target.id == c.pipeline_id:
        raise Rejected("pipeline", "promote_to_another")
    won = next((s for s in store().stages.of(c.pipeline_id) if s.kind == e.WON), None)
    if won is None:
        raise Refused("pipeline_has_no_won_stage")
    if c.stage_id != won.id:
        c = move(ctx, c.id, won.id)
    made = create(ctx, target.id, {"title": given.get("title") or c.title, "subject_type": c.subject_type,
                                   "subject_id": c.subject_id, "owner": given.get("owner") or c.owner_id,
                                   "source": c.source, **{k: given[k] for k in ("amount", "close_on", "stage")
                                                          if given.get(k) is not None}})
    made.came_from_id = c.id
    store().cards.save(made)
    c = store().cards.locked(c.id)
    c.went_to_id, c.updated_at = made.id, now()
    store().cards.save(c)
    ctx.emit(CardPromoted(card=c.id, container=c.container_id, to=made.id))
    return c, made


def move_subject(subject_type: str, old: str, new: str) -> int:
    found = store().cards.of_subject(subject_type, str(old))
    for c in found:
        c.subject_id, c.updated_at = str(new), now()
        store().cards.save(c)
    return len(found)
