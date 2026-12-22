"""How pipelines and cards are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context

from ..application.ports import store, subject_of
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def stage(s: e.Stage) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "position": s.position, "kind": s.kind, "odds": s.odds,
            "stale_days": s.stale_days}


def pipeline(p: e.Pipeline, *, with_stages: bool = True) -> dict[str, Any]:
    out = {"id": p.id, "name": p.name, "purpose": p.purpose, "currency": p.currency, "archived": p.archived,
           "created_at": p.created_at}
    if with_stages:
        out["stages"] = [stage(s) for s in store().stages.of(p.id)]
    return out


def _about(ctx: Context, c: e.Card) -> str:
    if not c.subject_type:
        return ""
    try:
        return subject_of(c.subject_type).title(ctx, c.subject_id)
    except Rejected:
        return ""


def cards(ctx: Context, found: list[e.Card], at: datetime) -> list[dict[str, Any]]:
    stages = {s.id: s for p in {c.pipeline_id for c in found} for s in store().stages.of(p)}
    who = names(c.owner_id for c in found)
    out = []
    for c in found:
        s = stages[c.stage_id]
        out.append({"id": c.id, "pipeline": c.pipeline_id, "stage": c.stage_id, "stage_name": s.name,
                    "title": c.title, "status": c.status, "amount": c.amount, "odds": rules.odds_of(c, s),
                    "own_odds": c.odds, "weighted": rules.weighted(c, s), "close_on": c.close_on,
                    "owner": c.owner_id, "owner_name": who.get(c.owner_id, ""), "subject_type": c.subject_type,
                    "subject_id": c.subject_id, "subject_title": _about(ctx, c), "source": c.source, "note": c.note,
                    "lost_reason": c.lost_reason, "stale": rules.stale(c, s, at), "rank": c.rank,
                    "came_from": c.came_from_id, "went_to": c.went_to_id, "entered_at": c.entered_at,
                    "closed_at": c.closed_at, "created_at": c.created_at, "updated_at": c.updated_at})
    return out


def moves(found: list[e.Move]) -> list[dict[str, Any]]:
    who = names(m.by for m in found)
    return [{"from": m.from_stage_id, "to": m.to_stage_id, "by": m.by, "by_name": who.get(m.by, ""), "at": m.at}
            for m in found]
