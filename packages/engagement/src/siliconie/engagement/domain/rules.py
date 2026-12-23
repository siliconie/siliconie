"""Engagement's rules, given facts already fetched: decide, never fetch."""
from __future__ import annotations

import re
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

TYPE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
CODE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


def target_type(value: Any) -> str:
    text = value.strip().lower() if isinstance(value, str) else ""
    if not TYPE.match(text) or len(text) > e.TYPE_MAX:
        raise Rejected("target_type", "invalid")
    return text


def target_id(value: Any) -> str:
    text = str(value).strip() if value is not None else ""
    if not text:
        raise Rejected("target_id", "required")
    if len(text) > e.ID_MAX:
        raise Rejected("target_id", "too_long")
    return text


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    out = value.strip() if isinstance(value, str) else ""
    if required and not out:
        raise Rejected(field, "required")
    if len(out) > limit:
        raise Rejected(field, "too_long")
    return out


def code(value: Any, field: str = "code") -> str:
    out = value.strip().lower() if isinstance(value, str) else ""
    if not CODE.match(out):
        raise Rejected(field, "invalid")
    return out


def check_rules(rules: e.Rules) -> e.Rules:
    """A target owner's rules, checked once when they are read: a broken owner refuses rather than guesses."""
    unknown = set(rules.actions) - e.ACTIONS
    if unknown:
        raise ValueError(f"unknown engagement actions: {sorted(unknown)}")
    if rules.reactions.max_per_person < 1:
        raise ValueError("max_per_person must be at least 1")
    r = rules.ratings
    if r.low < 0 or r.high <= r.low or r.high > 10 or not 1 <= r.review_max <= e.REVIEW_MAX:
        raise ValueError("a rating scale needs 0 <= low < high <= 10, and 1 <= review_max <= 2000")
    if len(r.criteria) > 10 or any(not c or len(c) > 40 for c in r.criteria):
        raise ValueError("at most ten rating criteria, each named in 1 to 40 characters")
    return rules


def allow(rules: e.Rules, action: str) -> None:
    if not rules.allows(action):
        raise Refused(f"{action}_not_allowed")


def reaction_value(rules: e.Rules, kind: str, value: Any) -> str:
    """The emoji or sticker id to keep, checked against the target's rules (a sticker's existence is checked by the
    caller, who can read it)."""
    if kind not in e.REACTION_KINDS:
        raise Rejected("kind", "invalid")
    out = text(value, "value", e.EMOJI_MAX if kind == e.EMOJI else 64, required=True)
    if kind == e.STICKER:
        if not rules.reactions.stickers:
            raise Refused("stickers_not_allowed")
    elif rules.reactions.emojis and out not in rules.reactions.emojis:
        raise Refused("reaction_not_available")
    return out


def react(rules: e.Rules, mine: list[e.Reaction], kind: str, value: str) -> tuple[str, list[e.Reaction]]:
    """What pressing a reaction does, given the person's reactions already there: ``("removed", [it])`` when it was
    pressed already, ``("changed", [the old one])`` when it switches, ``("added", [])`` otherwise. The second item is
    what to take away."""
    allow(rules, e.REACT)
    same = [r for r in mine if r.kind == kind and r.value == value]
    if same:
        if not rules.reactions.allow_remove:
            raise Refused("reaction_final")
        return "removed", same
    if len(mine) >= rules.reactions.max_per_person:
        if rules.reactions.max_per_person == 1 and rules.reactions.allow_change:
            return "changed", mine[:1]
        raise Refused("reaction_final" if rules.reactions.max_per_person == 1 else "reaction_limit")
    return "added", []


def rating(rules: e.Rules, value: Any, review: Any, criteria: Any = None) -> tuple[int, str, dict[str, int]]:
    allow(rules, e.RATE)
    r = rules.ratings

    def one(v: Any, field: str) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or not r.low <= v <= r.high:
            raise Rejected(field, "out_of_range")
        return v

    words = text(review, "review", r.review_max)
    if words and not r.reviews:
        raise Rejected("review", "reviews_off")
    parts: dict[str, int] = {}
    if criteria:
        if not isinstance(criteria, dict) or set(criteria) - set(r.criteria):
            raise Rejected("criteria", "unknown_criteria")
        parts = {k: one(criteria[k], "criteria") for k in r.criteria if k in criteria}
    return one(value, "value"), words, parts


def averages(rows: Any, names: tuple[str, ...]) -> dict[str, float]:
    """Each named part's average over the ratings that gave it."""
    out = {}
    for n in names:
        got = [r.criteria[n] for r in rows if n in r.criteria]
        if got:
            out[n] = round(sum(got) / len(got), 2)
    return out


def report(reason: Any, details: Any) -> tuple[str, str]:
    if reason not in e.REPORT_REASONS:
        raise Rejected("reason", "invalid")
    said = text(details, "details", e.DETAILS_MAX, required=reason == "other")
    return reason, said


def decide(report: e.Report, status: Any) -> str:
    """open -> under_review | resolved | dismissed; under_review -> resolved | dismissed. A closed report stays
    closed."""
    if status not in (e.UNDER_REVIEW, e.RESOLVED, e.DISMISSED):
        raise Rejected("status", "invalid")
    if report.status in e.CLOSED:
        raise Refused("report_closed")
    if status == report.status:
        raise Refused("report_unchanged")
    return status


def reaction_key(kind: str, value: str) -> str:
    return f"{kind}:{value}"


def count(counter: e.Counter, field: str, delta: int, key: str = "") -> None:
    """Move one of a counter's totals, never below zero."""
    if field == "reactions":
        left = max(0, counter.reactions.get(key, 0) + delta)
        if left:
            counter.reactions[key] = left
        else:
            counter.reactions.pop(key, None)
        counter.reactions_total = max(0, counter.reactions_total + delta)
    elif field == "ratings":
        left = max(0, counter.ratings.get(key, 0) + delta)
        if left:
            counter.ratings[key] = left
        else:
            counter.ratings.pop(key, None)
        counter.ratings_count = max(0, counter.ratings_count + delta)
        counter.ratings_sum = max(0, counter.ratings_sum + delta * int(key))
    else:
        setattr(counter, field, max(0, getattr(counter, field) + delta))


def average(counter: e.Counter) -> float | None:
    return round(counter.ratings_sum / counter.ratings_count, 2) if counter.ratings_count else None
