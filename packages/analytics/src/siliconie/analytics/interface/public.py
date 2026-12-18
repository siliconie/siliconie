"""What any browser may do, signed in or not: send its events, and ask what to show."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import collecting, experiments, recommending
from ..application.ports import refusals

COLLECT = "analytics.collect"
LOOK = "analytics.public"
COLLECT_LIMIT = (Limit(120, 60, per="address"), Limit(3000, 3600, per="address"))
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class Batch:
    events: list[dict[str, Any]]  # each: kind, at, route, component, subject_type, subject_id, place, ...
    visitor: UUID | None = None  # a random id the browser keeps; left out when it keeps nothing
    batch: UUID | None = None  # sent again after a failure, it is counted once
    session: UUID | None = None
    consent: str = "essential"  # what the person chose in the browser
    dnt: bool = False  # the browser asks not to be tracked (Do Not Track or Global Privacy Control)


@command(COLLECT, permission=COLLECT, anonymous=True, limits=COLLECT_LIMIT)
def collect(ctx: Context, data: Batch) -> dict[str, Any]:
    """Keep a browser's events, as much as the person allows. Without consent beyond ``essential``, nothing links
    them to a browser or a person: they are only counted."""
    with refusals():
        return collecting.collect(ctx, batch=data.batch, visitor=data.visitor, consent=data.consent, dnt=data.dnt,
                                  session=data.session, events=list(data.events or []))


@dataclass
class Trending:
    subject_type: str = recommending.LISTING
    place: UUID | None = None
    days: int = 7
    limit: int = 20


def _shaped(found: list[tuple[str, float]]) -> list[dict[str, Any]]:
    return [{"id": k, "score": v} for k, v in found]


@query("analytics.trending", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def trending(ctx: Context, data: Trending) -> dict[str, Any]:
    """What people engaged with most lately, in the whole platform or one place."""
    return {"items": _shaped(recommending.trending(data.subject_type, container=data.place,
                                                   days=max(1, min(data.days, 90)), limit=max(1, min(data.limit, 50))))}


@dataclass
class Like:
    id: str
    subject_type: str = recommending.LISTING
    limit: int = 20


@query("analytics.similar", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def similar(ctx: Context, data: Like) -> dict[str, Any]:
    """Things people took together with this one: viewed in the same visit, or bought by the same people."""
    return {"items": _shaped(recommending.similar(data.id, data.subject_type, limit=max(1, min(data.limit, 50))))}


@dataclass
class ForMe:
    subject_type: str = recommending.LISTING
    limit: int = 20


@query("analytics.recommend", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def recommend(ctx: Context, data: ForMe) -> dict[str, Any]:
    """Things for the caller: from what they did if they allow personalisation, otherwise what is popular now."""
    person = None if (ctx.actor.anonymous or ctx.actor.system) else ctx.actor.id
    found, how = recommending.for_person(person, data.subject_type, limit=max(1, min(data.limit, 50)))
    return {"items": _shaped(found), "how": how}


@dataclass
class Assign:
    code: str
    visitor: UUID | None = None


@query("analytics.experiment.variant", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def variant(ctx: Context, data: Assign) -> dict[str, Any]:
    """Which version of an experiment the caller sees: the same every time. None when it is not running."""
    from ..application import people

    signed_in = not (ctx.actor.anonymous or ctx.actor.system)
    who = people.key_of(ctx.actor.id, ctx) if signed_in else (str(data.visitor) if data.visitor else "")
    return {"code": data.code, "variant": experiments.variant(data.code, who)}


OPERATIONS = [collect, trending, similar, recommend, variant]
PERMISSIONS = [COLLECT, LOOK]
