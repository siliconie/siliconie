"""A place's pipelines and their cards, for its staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import boards, cards
from ..application.ports import now, refusals, store
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, CONFIGURE = "pipelines.read", "pipelines.manage", "pipelines.configure"
PERMISSIONS = [READ, WRITE, CONFIGURE]


def _given(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


# -- pipelines ------------------------------------------------------------------------------------------------------
@dataclass
class PipelineFilter:
    archived: bool = False
    purpose: str = ""


@query("pipelines.pipeline.list", permission=READ, audiences=MANAGE)
def pipeline_list(ctx: Context, data: PipelineFilter) -> dict[str, Any]:
    found = store().pipelines.of(ctx.container.id, archived=data.archived, purpose=data.purpose.lower())
    return {"items": [shapes.pipeline(p) for p in found]}


@dataclass
class One:
    id: UUID


@query("pipelines.pipeline.show", permission=READ, audiences=MANAGE)
def pipeline_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.pipeline(boards.get(ctx, data.id))


@dataclass
class CreatePipeline:
    name: str = ""
    template: str = ""  # sales, leads or hiring: its stages
    purpose: str = ""  # what it is for; the template's unless said
    currency: str = ""  # of its amounts, such as TZS
    stages: list[dict[str, Any]] = field(default_factory=list)  # name, kind (open, won, lost), odds, stale_days


@command("pipelines.pipeline.create", permission=CONFIGURE, audiences=MANAGE)
def pipeline_create(ctx: Context, data: CreatePipeline) -> dict[str, Any]:
    """A new pipeline, with its stages given or from a template."""
    with refusals():
        return shapes.pipeline(boards.create(ctx, vars(data)))


@dataclass(kw_only=True)
class UpdatePipeline:
    id: UUID
    name: str | None = None
    purpose: str | None = None
    currency: str | None = None  # only while no card has an amount
    archived: bool | None = None


@command("pipelines.pipeline.update", permission=CONFIGURE, audiences=MANAGE)
def pipeline_update(ctx: Context, data: UpdatePipeline) -> dict[str, Any]:
    with refusals():
        return shapes.pipeline(boards.change(ctx, data.id, _given(data)))


@query("pipelines.pipeline.summary", permission=READ, audiences=MANAGE)
def pipeline_summary(ctx: Context, data: One) -> dict[str, Any]:
    """Each stage: how many cards, their amount and weighted amount, and how many are stale."""
    at = now()
    with refusals():
        p = boards.get(ctx, data.id)
    found = store().cards.in_pipeline(p.id)
    out = []
    for s in store().stages.of(p.id):
        here = [c for c in found if c.stage_id == s.id]
        out.append({**shapes.stage(s), "cards": len(here),
                    "amount": sum((c.amount or Decimal(0) for c in here), Decimal("0.00")),
                    "weighted": sum((rules.weighted(c, s) for c in here), Decimal("0.00")),
                    "stale": sum(1 for c in here if rules.stale(c, s, at))})
    open_ = [x for x in out if x["kind"] == e.OPEN]
    return {"pipeline": shapes.pipeline(p, with_stages=False), "stages": out,
            "open_amount": sum((x["amount"] for x in open_), Decimal("0.00")),
            "open_weighted": sum((x["weighted"] for x in open_), Decimal("0.00")),
            "won": sum(x["cards"] for x in out if x["kind"] == e.WON),
            "lost": sum(x["cards"] for x in out if x["kind"] == e.LOST)}


# -- stages ---------------------------------------------------------------------------------------------------------
@dataclass
class AddStage:
    pipeline: UUID
    name: str
    kind: str = "open"
    odds: int | None = None
    stale_days: int | None = None
    position: int | None = None  # where, from 0; at the end unless said


@command("pipelines.stage.add", permission=CONFIGURE, audiences=MANAGE)
def stage_add(ctx: Context, data: AddStage) -> dict[str, Any]:
    with refusals():
        boards.add_stage(ctx, data.pipeline, _given(data, ("pipeline", "position")), data.position)
        return shapes.pipeline(boards.get(ctx, data.pipeline))


@dataclass(kw_only=True)
class UpdateStage:
    id: UUID
    name: str | None = None
    kind: str | None = None  # only while it has no cards
    odds: int | None = None
    stale_days: int | None = None  # 0: never stale
    position: int | None = None


@command("pipelines.stage.update", permission=CONFIGURE, audiences=MANAGE)
def stage_update(ctx: Context, data: UpdateStage) -> dict[str, Any]:
    with refusals():
        s = boards.change_stage(ctx, data.id, _given(data))
        return shapes.pipeline(boards.get(ctx, s.pipeline_id))


@dataclass
class RemoveStage:
    id: UUID
    move_to: UUID | None = None  # a stage of the same kind for its cards


@command("pipelines.stage.remove", permission=CONFIGURE, audiences=MANAGE)
def stage_remove(ctx: Context, data: RemoveStage) -> dict[str, Any]:
    with refusals():
        p, _ = boards.stage(ctx, data.id)
        boards.remove_stage(ctx, data.id, data.move_to)
        return shapes.pipeline(p)


# -- cards ----------------------------------------------------------------------------------------------------------
@dataclass
class CardFilter(Page):
    pipeline: UUID | None = None
    stage: UUID | None = None
    status: str = ""  # open, won or lost
    mine: bool = False
    owner: UUID | None = None
    subject_type: str = ""  # those about one record: give both; without a pipeline, in any of the place's
    subject_id: str = ""
    text: str = ""


@query("pipelines.card.list", permission=READ, audiences=MANAGE)
def card_list(ctx: Context, data: CardFilter) -> dict[str, Any]:
    """A pipeline's cards, oldest first; or, without one, those about a record in any of the place's pipelines."""
    at = now()
    with refusals():
        if data.status and data.status not in e.KINDS:
            raise Rejected("status", "invalid_stage_kind")
        owner = ctx.actor.id if data.mine else data.owner
        if data.pipeline is None:
            if not data.subject_type:
                raise Rejected("pipeline", "required")
            found = [c for c in store().cards.of_subject(data.subject_type, data.subject_id)
                     if c.container_id == ctx.container.id]
            return {"items": shapes.cards(ctx, found, at), "next": None}
        p = boards.get(ctx, data.pipeline)
        out = page_of(ctx, lambda after, limit: store().cards.page(
            p.id, after, limit, stage=data.stage, status=data.status, owner=owner, subject_type=data.subject_type,
            subject_id=data.subject_id, text=rules.text(data.text, "text", 100)), data, lambda c: c)
    return {**out, "items": shapes.cards(ctx, out["items"], at)}


@query("pipelines.board.show", permission=READ, audiences=MANAGE)
def board_show(ctx: Context, data: One) -> dict[str, Any]:
    """A pipeline as a board: its stages in order, each with its cards top first (up to 200 a stage)."""
    at = now()
    with refusals():
        p = boards.get(ctx, data.id)
    return {**shapes.pipeline(p, with_stages=False),
            "stages": [{**shapes.stage(s), "cards": shapes.cards(ctx, store().cards.of_stage(s.id, 200), at)}
                       for s in store().stages.of(p.id)]}


@query("pipelines.card.show", permission=READ, audiences=MANAGE)
def card_show(ctx: Context, data: One) -> dict[str, Any]:
    """A card and the stages it went through."""
    with refusals():
        c = cards.get(ctx, data.id)
    return {**shapes.cards(ctx, [c], now())[0], "moves": shapes.moves(store().moves.of(c.id))}


@dataclass
class CardDetails:
    title: str | None = None
    amount: Decimal | None = None  # in the pipeline's currency
    odds: int | None = None  # percent; the stage's unless said
    close_on: date | None = None
    owner: UUID | None = None  # the member who looks after it; the caller unless said
    subject_type: str | None = None  # what it is about, such as contact
    subject_id: str | None = None
    source: str | None = None
    note: str | None = None


@dataclass(kw_only=True)
class CreateCard(CardDetails):
    pipeline: UUID
    stage: UUID | None = None  # an open stage; the first unless said


@command("pipelines.card.create", permission=WRITE, audiences=MANAGE)
def card_create(ctx: Context, data: CreateCard) -> dict[str, Any]:
    with refusals():
        return shapes.cards(ctx, [cards.create(ctx, data.pipeline, _given(data, ("pipeline",)))], now())[0]


@dataclass(kw_only=True)
class UpdateCard(CardDetails):
    id: UUID


@command("pipelines.card.update", permission=WRITE, audiences=MANAGE)
def card_update(ctx: Context, data: UpdateCard) -> dict[str, Any]:
    with refusals():
        return shapes.cards(ctx, [cards.change(ctx, data.id, _given(data))], now())[0]


@dataclass
class MoveCard:
    id: UUID
    stage: UUID
    after: UUID | None = None  # just below this card in the stage; at the top unless said
    lost_reason: str = ""  # into a lost stage


@command("pipelines.card.move", permission=WRITE, audiences=MANAGE)
def card_move(ctx: Context, data: MoveCard) -> dict[str, Any]:
    """Into a stage of its pipeline, or to another place in its stage. Out of a won or lost stage opens it again."""
    with refusals():
        return shapes.cards(ctx, [cards.move(ctx, data.id, data.stage, after=data.after,
                                             lost_reason=data.lost_reason)], now())[0]


@dataclass
class Promote:
    id: UUID
    pipeline: UUID  # where it goes on
    title: str = ""  # of the new card; this one's unless said
    amount: Decimal | None = None
    close_on: date | None = None
    owner: UUID | None = None
    stage: UUID | None = None


@command("pipelines.card.promote", permission=WRITE, audiences=MANAGE)
def card_promote(ctx: Context, data: Promote) -> dict[str, Any]:
    """Win it here and go on in another pipeline, about the same record: a lead becomes a deal."""
    with refusals():
        old, new = cards.promote(ctx, data.id, data.pipeline, _given(data, ("id", "pipeline")))
        shown = shapes.cards(ctx, [old, new], now())
    return {"card": shown[0], "promoted_to": shown[1]}


OPERATIONS = [pipeline_list, pipeline_show, pipeline_create, pipeline_update, pipeline_summary, stage_add,
              stage_update, stage_remove, card_list, board_show, card_show, card_create, card_update, card_move,
              card_promote]
