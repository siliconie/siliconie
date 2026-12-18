"""Rolling up: each day's events counted per thing and per search, pairs of things people take together, and
raw events pruned after the days the platform keeps them."""
from __future__ import annotations

from datetime import date, timedelta
from itertools import combinations
from typing import Any

from siliconie.kernel import Context

from ..domain import entities as e
from ..domain import rules
from .ports import now, store

MAX_BASKET = 20  # a session's or person's things counted for pairs; more than this is browsing, not a basket
TOP_PAIRS = 20  # pairs kept for each thing


def rollup(day: date) -> dict[str, int]:
    """Count one day again from its events. Safe to run any number of times."""
    s = store()
    items = s.events.item_days(day)
    searches = s.events.search_days(day)
    s.item_days.replace(day, items)
    s.search_days.replace(day, searches)
    return {"items": len(items), "searches": len(searches)}


def _pairs(baskets: list[list[tuple[str, str]]], kind: str) -> list[e.Pair]:
    scores: dict[tuple[str, str, str], float] = {}
    for basket in baskets:
        unique = sorted(set(basket))[:MAX_BASKET]
        for (ta, a), (tb, b) in combinations(unique, 2):
            if ta != tb:
                continue
            for x, y in ((a, b), (b, a)):
                scores[(ta, x, y)] = scores.get((ta, x, y), 0.0) + 1.0
    by_first: dict[tuple[str, str], list[e.Pair]] = {}
    for (t, a, b), score in scores.items():
        by_first.setdefault((t, a), []).append(e.Pair(subject_type=t, a=a, b=b, kind=kind, score=score))
    out: list[e.Pair] = []
    for found in by_first.values():
        out.extend(sorted(found, key=lambda p: -p.score)[:TOP_PAIRS])
    return out


def pairs(days: int = 30) -> dict[str, int]:
    """Things viewed in the same session, and bought by the same person, over recent days."""
    s, since = store(), now() - timedelta(days=days)
    viewed = _pairs(s.events.baskets(e.VIEW, since, "session", 50000), e.CO_VIEW)
    bought = _pairs(s.events.baskets(e.PURCHASE, since, "key", 50000), e.CO_BUY)
    s.pairs.replace(e.CO_VIEW, viewed)
    s.pairs.replace(e.CO_BUY, bought)
    return {"co_view": len(viewed), "co_buy": len(bought)}


def raw_days(ctx: Context | None) -> int:
    try:
        return max(7, int(ctx.settings("analytics.raw_days"))) if ctx is not None else rules.RAW_DAYS
    except Exception:
        return rules.RAW_DAYS


def prune(ctx: Context | None = None) -> dict[str, int]:
    s, at = store(), now()
    before = at - timedelta(days=raw_days(ctx))
    return {"events": s.events.delete_before(before), "sessions": s.sessions.delete_before(before),
            "batches": s.batches.delete_before(at - timedelta(days=3))}


def nightly(ctx: Context | None = None) -> dict[str, Any]:
    """Yesterday and today counted again, pairs rebuilt, old events pruned."""
    today = now().date()
    out: dict[str, Any] = {"days": [rollup(today - timedelta(days=1)), rollup(today)]}
    out["pairs"] = pairs()
    out["pruned"] = prune(ctx)
    return out
