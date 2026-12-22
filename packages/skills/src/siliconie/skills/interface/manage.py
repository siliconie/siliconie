"""A place's skills catalogue, who holds what, and what targets need, for its staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import catalogue
from ..application.ports import refusals, store
from ..domain import rules
from . import shapes

MANAGE = ["manage"]
READ, WRITE, CONFIGURE = "skills.read", "skills.manage", "skills.configure"
PERMISSIONS = [READ, WRITE, CONFIGURE]


def _given(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


# -- the catalogue --------------------------------------------------------------------------------------------------
@dataclass
class SkillFilter:
    category: str = ""
    text: str = ""
    archived: bool = False


@query("skills.skill.list", permission=READ, audiences=MANAGE)
def skill_list(ctx: Context, data: SkillFilter) -> dict[str, Any]:
    with refusals():
        text = rules.text(data.text, "text", 80)
    return {"items": [shapes.skill(s) for s in store().skills.of(ctx.container.id, archived=data.archived,
                                                                 category=data.category, text=text)]}


@dataclass
class SkillDetails:
    name: str | None = None
    category: str | None = None  # such as languages, software or driving
    description: str | None = None


@command("skills.skill.create", permission=CONFIGURE, audiences=MANAGE)
def skill_create(ctx: Context, data: SkillDetails) -> dict[str, Any]:
    with refusals():
        return shapes.skill(catalogue.create(ctx, _given(data)))


@dataclass(kw_only=True)
class UpdateSkill(SkillDetails):
    id: UUID
    archived: bool | None = None  # nobody new can say they hold it, and no new needs


@command("skills.skill.update", permission=CONFIGURE, audiences=MANAGE)
def skill_update(ctx: Context, data: UpdateSkill) -> dict[str, Any]:
    with refusals():
        return shapes.skill(catalogue.change(ctx, data.id, _given(data)))


@dataclass
class Holders:
    skill: UUID
    at_least: int = 1  # a level from 1 to 4
    verified: bool = False  # only those staff confirmed


@query("skills.skill.holders", permission=READ, audiences=MANAGE)
def skill_holders(ctx: Context, data: Holders) -> dict[str, Any]:
    """Who here holds a skill, best first."""
    with refusals():
        s = catalogue.skill(ctx, data.skill)
        rules.level(data.at_least)
    found = [h for h in store().holdings.with_skill(s.id, at_least=data.at_least, verified=data.verified)
             if h.container_id == ctx.container.id]
    return {"skill": shapes.skill(s), "items": shapes.held(found)}


# -- people ---------------------------------------------------------------------------------------------------------
@dataclass
class Person:
    person: UUID


@query("skills.person.show", permission=READ, audiences=MANAGE)
def person_show(ctx: Context, data: Person) -> dict[str, Any]:
    return {"items": shapes.held(store().holdings.of_person(ctx.container.id, data.person))}


@dataclass
class Holding:
    person: UUID
    skill: UUID
    level: int  # 1 beginner, 2 intermediate, 3 advanced, 4 expert
    since: date | None = None
    evidence: str | None = None  # how it is known: a certificate, a test, work seen


@command("skills.person.set", permission=WRITE, audiences=MANAGE)
def person_set(ctx: Context, data: Holding) -> dict[str, Any]:
    """Say a member holds a skill at a level, confirmed by the caller."""
    with refusals():
        return shapes.held([catalogue.hold(ctx, data.person, _given(data, ("person",)), verify=True)])[0]


@command("skills.holding.remove", permission=WRITE, audiences=MANAGE)
def holding_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        catalogue.drop(ctx, data.id, own=False)
    return {"removed": True}


# -- needs and fit --------------------------------------------------------------------------------------------------
@dataclass
class Target:
    target_type: str  # such as position
    target_id: str


@query("skills.need.list", permission=READ, audiences=MANAGE)
def need_list(ctx: Context, data: Target) -> dict[str, Any]:
    with refusals():
        kind, key, title = catalogue.target(ctx, data.target_type, data.target_id)
    return {"target_type": kind, "target_id": key, "title": title, "items": shapes.needs(store().needs.of(kind, key))}


@dataclass(kw_only=True)
class SetNeed(Target):
    skill: UUID
    level: int = 1
    required: bool = True  # else nice to have


@command("skills.need.set", permission=CONFIGURE, audiences=MANAGE)
def need_set(ctx: Context, data: SetNeed) -> dict[str, Any]:
    """A target needs a skill at least at a level. Said again, its level and whether it is required change."""
    with refusals():
        n = catalogue.need(ctx, data.target_type, data.target_id, {"skill": data.skill, "level": data.level,
                                                                    "required": data.required})
    return shapes.needs([n])[0]


@command("skills.need.remove", permission=CONFIGURE, audiences=MANAGE)
def need_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        catalogue.unneed(ctx, data.id)
    return {"removed": True}


@dataclass(kw_only=True)
class FitOf(Target):
    person: UUID


@query("skills.fit.show", permission=READ, audiences=MANAGE)
def fit_show(ctx: Context, data: FitOf) -> dict[str, Any]:
    """How a person's skills meet a target's needs: each met, short or missing, a score, and whether every
    required one is met."""
    with refusals():
        kind, key, title = catalogue.target(ctx, data.target_type, data.target_id)
    return {"title": title, **shapes.fit(store().needs.of(kind, key),
                                         catalogue.levels_of(ctx.container.id, data.person))}


@dataclass(kw_only=True)
class Rank(Target):
    limit: int = 20


@query("skills.fit.rank", permission=READ, audiences=MANAGE)
def fit_rank(ctx: Context, data: Rank) -> dict[str, Any]:
    """The members who best fit a target, from those holding any skill it needs: for a vacancy or a succession."""
    with refusals():
        kind, key, title = catalogue.target(ctx, data.target_type, data.target_id)
    needs = store().needs.of(kind, key)
    held = [h for h in store().holdings.with_any({n.skill_id for n in needs}) if h.container_id == ctx.container.id]
    by: dict[UUID, dict[UUID, int]] = {}
    for h in held:
        by.setdefault(h.person_id, {})[h.skill_id] = h.level
    who = shapes.names(by)
    ranked = sorted(({"person": p, "name": who.get(p, ""), **shapes.fit(needs, levels)} for p, levels in by.items()),
                    key=lambda r: (not r["ready"], -r["score"], r["name"]))
    return {"title": title, "items": ranked[:max(1, min(data.limit, 100))]}


OPERATIONS = [skill_list, skill_create, skill_update, skill_holders, person_show, person_set, holding_remove,
              need_list, need_set, need_remove, fit_show, fit_rank]
