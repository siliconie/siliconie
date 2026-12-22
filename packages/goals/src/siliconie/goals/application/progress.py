"""Measures, check-ins, and working progress out up the tree of goals."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store


def recompute(goal_id: UUID | None) -> None:
    """A goal's progress from its measures, else from the goals under it, unless it is set by hand; then its
    parent's, up the tree."""
    seen: set[UUID] = set()
    while goal_id is not None and goal_id not in seen:
        seen.add(goal_id)
        g = store().goals.get(goal_id)
        if g is None:
            return
        if not g.manual:
            measures = store().measures.of(g.id)
            under = [c for c in store().goals.children(g.id) if c.status not in (e.DROPPED, e.DRAFT, e.PROPOSED)]
            if measures:
                g.progress = rules.weighted([(rules.measured(m), m.weight) for m in measures])
            elif under:
                g.progress = rules.weighted([(c.progress, c.weight) for c in under])
            store().goals.save(g)
        goal_id = g.parent_id


def _measure(m: e.Measure, given: dict[str, Any]) -> None:
    if "title" in given:
        m.title = rules.text(given["title"], "title", 200, needed=True)
    if "kind" in given:
        if given["kind"] not in e.MEASURE_KINDS:
            raise Rejected("kind", "invalid_measure_kind")
        m.kind = given["kind"]
    for key in ("start", "target", "current"):
        if key in given:
            setattr(m, key, rules.number(given[key], key))
    if "unit" in given:
        m.unit = rules.text(given["unit"], "unit", 20)
    if "weight" in given:
        m.weight = rules.number(given["weight"], "weight", low=Decimal("0.1"), high=Decimal(100))
    if m.kind == e.DONE_OR_NOT:
        m.start, m.target = Decimal(0), Decimal(1)


def editable(g: e.Goal, who: str) -> None:
    if g.status in e.CLOSED:
        raise Refused("goal_closed")
    if who == "owner" and g.status != e.DRAFT:
        raise Refused("goal_agreed")


def add_measure(g: e.Goal, who: str, given: dict[str, Any]) -> e.Measure:
    editable(g, who)
    found = store().measures.of(g.id)
    if len(found) >= 10:
        raise Refused("too_many_measures")
    m = e.Measure(id=new_id(), goal_id=g.id, title="", position=len(found))
    _measure(m, {"title": "", **given})
    store().measures.add(m)
    recompute(g.id)
    return m


def measure(g: e.Goal, measure_id: Any) -> e.Measure:
    found = store().measures.get(as_uuid(measure_id, "measure") or new_id())
    if found is None or found.goal_id != g.id:
        raise Refused("no_such_measure")
    return found


def change_measure(g: e.Goal, who: str, measure_id: Any, given: dict[str, Any]) -> e.Measure:
    editable(g, who)
    m = measure(g, measure_id)
    _measure(m, given)
    store().measures.save(m)
    recompute(g.id)
    return m


def remove_measure(g: e.Goal, who: str, measure_id: Any) -> None:
    editable(g, who)
    store().measures.remove(measure(g, measure_id).id)
    recompute(g.id)


def check_in(ctx: Context, g: e.Goal, given: dict[str, Any]) -> e.Checkin:
    """Say where an active goal stands: its measures' values, its progress if it is set by hand, how sure you are,
    and a note."""
    if g.status != e.ACTIVE:
        raise Refused("goal_not_active")
    values = []
    for item in given.get("values") or []:
        if not isinstance(item, dict):
            raise Rejected("values", "invalid")
        m = measure(g, item.get("measure"))
        m.current = rules.number(item.get("value"), "values")
        store().measures.save(m)
        values.append({"measure": str(m.id), "value": str(m.current)})
    if given.get("progress") is not None:
        if store().measures.of(g.id) or not g.manual and store().goals.children(g.id):
            raise Refused("progress_is_worked_out")
        g.progress = rules.clamp(rules.number(given["progress"], "progress", low=Decimal(0), high=rules.HUNDRED))
        g.manual = True
    confidence = given.get("confidence") or ""
    if confidence and confidence not in e.CONFIDENCES:
        raise Rejected("confidence", "invalid_confidence")
    g.confidence = confidence or g.confidence
    store().goals.save(g)
    recompute(g.id)
    g = store().goals.get(g.id)
    c = e.Checkin(id=new_id(), goal_id=g.id, by=None if ctx.actor.system else ctx.actor.id, at=now(),
                  progress=g.progress, confidence=confidence, note=rules.text(given.get("note"), "note", 2000),
                  values=values)
    store().checkins.add(c)
    return c
