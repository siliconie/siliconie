"""A place's plans, their categories and their parameters, and the catalogue people choose from.

Changing a plan reaches its subscribers at their next charge (its price) or not at all (its parameters, which each
subscription copied when it started). A plan's currency never changes. Archiving a plan stops new subscriptions;
those running go on.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Conflict, Context, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from .events import PlanChanged
from .ports import now, refusals, store

UNSET: Any = object()


def _place(ctx: Context) -> UUID:
    return ctx.container.id


# -- categories ---------------------------------------------------------------

def category(ctx: Context, category_id: UUID) -> e.Category:
    c = store().categories.get(category_id)
    if c is None or c.container_id != _place(ctx):
        raise NotFound(code="category_not_found")
    return c


def categories(ctx: Context, archived: bool = False) -> list[e.Category]:
    return store().categories.of_place(_place(ctx), archived)


def create_category(ctx: Context, code: str, name: str, *, description: str = "", position: int = 0) -> e.Category:
    with refusals():
        c = e.Category(id=new_id(), container_id=_place(ctx), code=rules.code(code),
                       name=rules.text(name, "name", most=100, required=True),
                       description=rules.text(description, "description", most=500),
                       position=rules.whole(position, "position", least=0, most=10000),
                       created_at=now(), updated_at=now())
    if store().categories.by_code(c.container_id, c.code) is not None:
        raise Conflict(code="category_code_taken")
    store().categories.add(c)
    return c


def change_category(ctx: Context, category_id: UUID, *, name: Any = UNSET, description: Any = UNSET,
                    position: Any = UNSET, status: Any = UNSET) -> e.Category:
    c = category(ctx, category_id)
    with refusals():
        if name is not UNSET:
            c.name = rules.text(name, "name", most=100, required=True)
        if description is not UNSET:
            c.description = rules.text(description, "description", most=500)
        if position is not UNSET:
            c.position = rules.whole(position, "position", least=0, most=10000)
        if status is not UNSET:
            c.status = rules.choice(status, "status", (e.ACTIVE, e.ARCHIVED))
    c.updated_at = now()
    store().categories.save(c)
    return c


# -- plans --------------------------------------------------------------------

def plan(ctx: Context, plan_id: UUID) -> e.Plan:
    p = store().plans.get(plan_id)
    if p is None or p.container_id != _place(ctx):
        raise NotFound(code="plan_not_found")
    return p


def find(plan_id: UUID) -> e.Plan:
    """A plan of any place."""
    p = store().plans.get(plan_id)
    if p is None:
        raise NotFound(code="plan_not_found")
    return p


def plans(ctx: Context, archived: bool = False) -> list[e.Plan]:
    return store().plans.of_place(_place(ctx), archived)


def _category_id(ctx: Context, value: Any) -> UUID | None:
    if value in (None, ""):
        return None
    c = store().categories.get(UUID(str(value)))
    if c is None or c.container_id != _place(ctx):
        raise Rejected("category", "category_not_found")
    return c.id


def _shape(ctx: Context, p: e.Plan, given: dict[str, Any]) -> e.Plan:
    """Apply the fields given to a plan, checking each."""
    checks = {
        "name": lambda v: rules.text(v, "name", most=100, required=True),
        "price": rules.price,
        "interval": lambda v: rules.choice(v, "interval", e.INTERVALS),
        "every": lambda v: rules.whole(v, "every", least=1, most=12),
        "trial_days": lambda v: rules.whole(v, "trial_days", least=0, most=rules.MAX_TRIAL_DAYS),
        "description": lambda v: rules.note(v, "description", 2000),
        "features": lambda v: rules.items(v, "features"),
        "benefits": lambda v: rules.items(v, "benefits"),
        "labels": rules.labels,
        "badge": lambda v: rules.text(v, "badge", most=40),
        "kind": rules.kind,
        "position": lambda v: rules.whole(v, "position", least=0, most=10000),
        "visibility": lambda v: rules.choice(v, "visibility", e.VISIBILITIES),
        "category_id": lambda v: _category_id(ctx, v),
    }
    changes = {k: checks[k](v) for k, v in given.items() if v is not UNSET}
    return replace(p, **changes)


def _changed(ctx: Context, p: e.Plan) -> None:
    ctx.emit(PlanChanged(plan=p.id, container=p.container_id, status=p.status))


def create_plan(ctx: Context, code: str, name: str, price: Any, *, currency: str = "", **fields: Any) -> e.Plan:
    """Make a plan. ``fields`` are any of those ``change_plan`` takes."""
    at = now()
    with refusals():
        p = e.Plan(id=new_id(), container_id=_place(ctx), code=rules.code(code), name="", price=rules.price(price),
                   currency=rules.currency(currency or ctx.settings("payments.currency") or "TZS"),
                   created_by=ctx.actor.id if ctx.actor.is_a("person") else None, created_at=at, updated_at=at)
        p = _shape(ctx, p, {"name": name, **fields})
    if store().plans.by_code(p.container_id, p.code) is not None:
        raise Conflict(code="plan_code_taken")
    store().plans.add(p)
    _changed(ctx, p)
    return p


def change_plan(ctx: Context, plan_id: UUID, **fields: Any) -> e.Plan:
    """Change a plan: name, price, interval, every, trial_days, description, features, benefits, labels, badge,
    kind, position, visibility, category_id. A new price is charged from each subscriber's next period."""
    p = plan(ctx, plan_id)
    with refusals():
        p = _shape(ctx, p, fields)
    p.updated_at = now()
    store().plans.save(p)
    _changed(ctx, p)
    return p


def set_plan_status(ctx: Context, plan_id: UUID, status: str) -> e.Plan:
    p = plan(ctx, plan_id)
    p.status, p.updated_at = status, now()
    store().plans.save(p)
    _changed(ctx, p)
    return p


# -- parameters ---------------------------------------------------------------

def parameters(plan_id: UUID) -> list[e.Parameter]:
    return store().parameters.of_plan(plan_id)


def add_parameter(ctx: Context, plan_id: UUID, key: str, name: str, **fields: Any) -> e.Parameter:
    p = plan(ctx, plan_id)
    if store().parameters.get(p.id, str(key or "").strip()) is not None:
        raise Conflict(code="parameter_key_taken")
    if len(store().parameters.of_plan(p.id)) >= rules.MAX_PARAMETERS:
        raise Conflict(code="too_many_parameters")
    with refusals():
        made = rules.parameter(e.Parameter(id=new_id(), plan_id=p.id, key=key, name=name, **fields))
    store().parameters.add(made)
    return made


def change_parameter(ctx: Context, plan_id: UUID, key: str, **fields: Any) -> e.Parameter:
    p = plan(ctx, plan_id)
    found = store().parameters.get(p.id, key)
    if found is None:
        raise NotFound(code="parameter_not_found")
    with refusals():
        changed = rules.parameter(replace(found, **{k: v for k, v in fields.items() if v is not UNSET}))
    store().parameters.save(changed)
    return changed


def remove_parameter(ctx: Context, plan_id: UUID, key: str) -> None:
    p = plan(ctx, plan_id)
    if store().parameters.get(p.id, key) is None:
        raise NotFound(code="parameter_not_found")
    store().parameters.remove(p.id, key)


# -- the catalogue ------------------------------------------------------------

def visible(p: e.Plan, person: UUID | None) -> bool:
    """Whether someone may see and take a plan: a public one anyone; a members' one the place's members;
    one only a code gives, nobody."""
    if p.status != e.ACTIVE or p.visibility == "code":
        return False
    if p.visibility == "public":
        return True
    return person is not None and containers.is_member(person, p.container_id, through_ancestors=True)


def catalogue(container_id: UUID, person: UUID | None) -> dict[str, Any]:
    """A place's plans someone may take, by category, in order."""
    shown = [p for p in store().plans.of_place(container_id) if visible(p, person)]
    cats = {c.id: c for c in store().categories.of_place(container_id)}
    return {"categories": [c for c in cats.values() if any(p.category_id == c.id for p in shown)],
            "plans": shown, "parameters": {p.id: store().parameters.of_plan(p.id) for p in shown}}


def public(container_id: UUID | None, limit: int = 200) -> list[e.Plan]:
    return store().plans.public(container_id, limit)


def of_kind(container_id: UUID, kind: str) -> list[e.Plan]:
    return [p for p in store().plans.of_place(container_id) if p.kind == kind]
