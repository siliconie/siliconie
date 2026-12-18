"""Recommendations from what people did: trending things, things like a thing, and things for a person.
A person's own history shapes what they are shown only if they allow personalisation."""
from __future__ import annotations

import math
from datetime import timedelta
from uuid import UUID

from ..domain import entities as e
from ..domain import rules
from . import people
from .ports import now, store

LISTING = "surfacing.listing"


def trending(subject_type: str = LISTING, *, container: UUID | None = None, days: int = 7,
             limit: int = 20) -> list[tuple[str, float]]:
    """What people engaged with most lately, newer days counting more."""
    today = now().date()
    rows = store().item_days.between(today - timedelta(days=days - 1), today, container=container,
                                     subject_type=subject_type)
    scores: dict[str, float] = {}
    for row in rows:
        age = (today - row.day).days
        decay = math.exp(-age / max(days / 2, 1))
        value = sum(rules.weight(kind) * count for kind, count in row.counts.items())
        scores[row.subject_id] = scores.get(row.subject_id, 0.0) + value * decay
    return sorted(((k, round(v, 3)) for k, v in scores.items() if v > 0), key=lambda kv: -kv[1])[:limit]


def similar(subject_id: str, subject_type: str = LISTING, *, limit: int = 20) -> list[tuple[str, float]]:
    """Things people took together with this one: bought together counts three times viewed together."""
    scores: dict[str, float] = {}
    for pair in store().pairs.of(subject_type, [str(subject_id)], 200):
        scores[pair.b] = scores.get(pair.b, 0.0) + pair.score * (3.0 if pair.kind == e.CO_BUY else 1.0)
    scores.pop(str(subject_id), None)
    return sorted(scores.items(), key=lambda kv: -kv[1])[:limit]


def for_person(person: UUID | None, subject_type: str = LISTING, *, limit: int = 20,
               personal: bool = True) -> tuple[list[tuple[str, float]], str]:
    """Things for a person, and how they were chosen: ``personal`` from their history, else ``trending``."""
    if person is None or not personal or not rules.allows(people.level_of(person), e.PERSONALISATION):
        return trending(subject_type, limit=limit), "trending"
    history = store().events.recent_of_key(people.key_of(person), now() - timedelta(days=30), 500)
    seeds: dict[str, float] = {}
    for item in history:
        if item.subject_type == subject_type and item.subject_id:
            seeds[item.subject_id] = seeds.get(item.subject_id, 0.0) + rules.weight(item.kind)
    seeds = {k: v for k, v in seeds.items() if v > 0}
    if not seeds:
        return trending(subject_type, limit=limit), "trending"
    top = sorted(seeds, key=lambda k: -seeds[k])[:30]
    scores: dict[str, float] = {}
    for pair in store().pairs.of(subject_type, top, 1000):
        boost = 3.0 if pair.kind == e.CO_BUY else 1.0
        scores[pair.b] = scores.get(pair.b, 0.0) + pair.score * boost * seeds.get(pair.a, 0.0)
    bought = {i.subject_id for i in history if i.kind == e.PURCHASE}
    for k in bought:
        scores.pop(k, None)
    found = sorted(scores.items(), key=lambda kv: -kv[1])[:limit]
    if len(found) < limit:  # not enough history: fill with what is popular now
        have = {k for k, _ in found} | bought
        found += [(k, v) for k, v in trending(subject_type, limit=limit * 2) if k not in have][:limit - len(found)]
    return found, "personal"
