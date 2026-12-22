"""A place's pipelines and their stages."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store


def get(ctx: Context, pipeline_id: Any) -> e.Pipeline:
    found = store().pipelines.get(as_uuid(pipeline_id, "pipeline") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_pipeline")
    return found


def stage(ctx: Context, stage_id: Any) -> tuple[e.Pipeline, e.Stage]:
    found = store().stages.get(as_uuid(stage_id, "stage") or new_id())
    if found is None:
        raise Refused("no_such_stage")
    return get(ctx, found.pipeline_id), found


def create(ctx: Context, given: dict[str, Any]) -> e.Pipeline:
    template = given.get("template") or ""
    if template and template not in e.TEMPLATES:
        raise Rejected("template", "no_such_template")
    raw = given.get("stages") or [{"name": n, "kind": k, "odds": o} for n, k, o in e.TEMPLATES.get(template, [])]
    found = rules.stages(raw)
    p = e.Pipeline(id=new_id(), container_id=ctx.container.id,
                   name=rules.text(given.get("name") or template.title(), "name", 100, needed=True),
                   purpose=rules.text(given.get("purpose") or template, "purpose", 40).lower(),
                   currency=rules.currency(given.get("currency")), created_at=now())
    store().pipelines.add(p)
    for i, (name, kind, odds, stale) in enumerate(found):
        store().stages.add(e.Stage(id=new_id(), pipeline_id=p.id, name=name, position=i, kind=kind, odds=odds,
                                   stale_days=stale))
    return p


def change(ctx: Context, pipeline_id: Any, given: dict[str, Any]) -> e.Pipeline:
    get(ctx, pipeline_id)
    p = store().pipelines.locked(as_uuid(pipeline_id, "pipeline"))
    if "name" in given:
        p.name = rules.text(given["name"], "name", 100, needed=True)
    if "purpose" in given:
        p.purpose = rules.text(given["purpose"], "purpose", 40).lower()
    if "currency" in given:
        found = rules.currency(given["currency"])
        if found != p.currency and any(c.amount is not None for c in store().cards.in_pipeline(p.id)):
            raise Refused("pipeline_has_amounts")
        p.currency = found
    if "archived" in given:
        p.archived = bool(given["archived"])
    store().pipelines.save(p)
    return p


def _renumber(stages: list[e.Stage]) -> None:
    for i, s in enumerate(stages):
        if s.position != i:
            s.position = i
            store().stages.save(s)


def add_stage(ctx: Context, pipeline_id: Any, given: dict[str, Any], at: Any = None) -> e.Stage:
    p = get(ctx, pipeline_id)
    have = store().stages.of(p.id)
    if len(have) >= rules.MOST_STAGES:
        raise Rejected("stages", "too_many")
    name, kind, odds, stale = rules.one_stage(given, "name")
    if name.lower() in {s.name.lower() for s in have}:
        raise Rejected("name", "stage_names_repeat")
    where = len(have) if at is None else max(0, min(int(at), len(have)))
    s = e.Stage(id=new_id(), pipeline_id=p.id, name=name, position=where, kind=kind, odds=odds, stale_days=stale)
    for later in have[where:]:
        later.position += 1
        store().stages.save(later)
    store().stages.add(s)
    return s


def change_stage(ctx: Context, stage_id: Any, given: dict[str, Any]) -> e.Stage:
    p, s = stage(ctx, stage_id)
    others = [x for x in store().stages.of(p.id) if x.id != s.id]
    if "name" in given:
        s.name = rules.text(given["name"], "name", 60, needed=True)
        if s.name.lower() in {x.name.lower() for x in others}:
            raise Rejected("name", "stage_names_repeat")
    if "kind" in given and given["kind"] != s.kind:
        if store().cards.count_in(s.id):
            raise Refused("stage_has_cards")
        s.kind = rules.kind(given["kind"])
        if s.kind != e.OPEN and not any(x.kind == e.OPEN for x in others):
            raise Rejected("kind", "needs_an_open_stage")
    if "odds" in given:
        s.odds = rules.odds(given["odds"]) or 0
    if "stale_days" in given:
        s.stale_days = rules.days(given["stale_days"]) if given["stale_days"] else None
    store().stages.save(s)
    if "position" in given:
        ordered = others[:]
        ordered.insert(max(0, min(int(given["position"]), len(others))), s)
        _renumber(ordered)
    return s


def remove_stage(ctx: Context, stage_id: Any, move_to: Any = None) -> None:
    """Take a stage away. Its cards go to ``move_to`` first, a stage of the same kind in the same pipeline."""
    p, s = stage(ctx, stage_id)
    others = [x for x in store().stages.of(p.id) if x.id != s.id]
    if s.kind == e.OPEN and not any(x.kind == e.OPEN for x in others):
        raise Refused("needs_an_open_stage")
    cards = store().cards.of_stage(s.id, limit=100000)
    if cards:
        target = next((x for x in others if x.id == as_uuid(move_to, "move_to")), None)
        if target is None or target.kind != s.kind:
            raise Rejected("move_to", "move_cards_first")
        for c in cards:
            c.stage_id, c.updated_at = target.id, now()
            store().cards.save(c)
    store().stages.remove(s.id)
    _renumber(others)
