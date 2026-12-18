"""Reports: what happened over some days, for one place or the whole platform."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Invalid

from ..domain import entities as e
from .ports import now, store

FUNNEL = (e.VIEW, e.ADD_TO_CART, e.PURCHASE)
MAX_DAYS = 366


def _days(days: int) -> tuple[date, date]:
    if not 1 <= days <= MAX_DAYS:
        raise Invalid(fields={"days": "invalid_report_days"})
    until = now().date()
    return until - timedelta(days=days - 1), until


def _titles(ids: list[str]) -> dict[str, dict[str, Any]]:
    try:
        from siliconie.surfacing.interface import api as surfacing
    except ImportError:
        return {}
    try:
        return {str(k): v for k, v in surfacing.briefs(ids).items()}
    except Exception:
        return {}


def _items(rows: list[e.ItemDay], limit: int = 10) -> list[dict[str, Any]]:
    by: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        found = by.setdefault((row.subject_type, row.subject_id),
                              {"type": row.subject_type, "id": row.subject_id, "counts": {}, "revenue": Decimal(0)})
        for kind, count in row.counts.items():
            found["counts"][kind] = found["counts"].get(kind, 0) + count
        found["revenue"] += row.revenue
    ranked = sorted(by.values(), key=lambda x: (-x["counts"].get(e.PURCHASE, 0), -x["counts"].get(e.VIEW, 0)))
    top = ranked[:limit]
    names = _titles([x["id"] for x in top if x["type"] == "surfacing.listing"])
    for x in top:
        brief = names.get(x["id"]) or {}
        x["title"] = brief.get("title")
        x["revenue"] = str(x["revenue"])
    return top


def _searches(rows: list[e.SearchDay], limit: int = 10) -> dict[str, Any]:
    by: dict[str, dict[str, int]] = {}
    for row in rows:
        found = by.setdefault(row.query, {"searches": 0, "zero_results": 0, "clicks": 0})
        found["searches"] += row.searches
        found["zero_results"] += row.zero_results
        found["clicks"] += row.clicks
    top = sorted(by.items(), key=lambda kv: -kv[1]["searches"])[:limit]
    empty = sorted(((q, v) for q, v in by.items() if v["zero_results"]), key=lambda kv: -kv[1]["zero_results"])
    return {"top": [{"query": q, **v} for q, v in top], "no_results": [{"query": q, **v} for q, v in empty[:limit]],
            "total": sum(v["searches"] for v in by.values())}


def _summary(rows: list[e.ItemDay], since: date, until: date) -> dict[str, Any]:
    totals: dict[str, int] = {}
    series: dict[date, dict[str, Any]] = {}
    revenue = Decimal(0)
    for row in rows:
        day = series.setdefault(row.day, {"day": row.day.isoformat(), "views": 0, "purchases": 0,
                                          "revenue": Decimal(0)})
        for kind, count in row.counts.items():
            totals[kind] = totals.get(kind, 0) + count
        day["views"] += row.counts.get(e.VIEW, 0)
        day["purchases"] += row.counts.get(e.PURCHASE, 0)
        day["revenue"] += row.revenue
        revenue += row.revenue
    days = []
    at = since
    while at <= until:
        day = series.get(at) or {"day": at.isoformat(), "views": 0, "purchases": 0, "revenue": Decimal(0)}
        days.append({**day, "revenue": str(day["revenue"])})
        at += timedelta(days=1)
    steps = [{"step": kind, "count": totals.get(kind, 0)} for kind in FUNNEL]
    for before, step in zip(steps, steps[1:]):
        step["rate"] = round(step["count"] / before["count"], 4) if before["count"] else None
    return {"totals": totals, "revenue": str(revenue), "funnel": steps, "days": days}


def place(container: UUID, days: int = 30) -> dict[str, Any]:
    since, until = _days(days)
    s = store()
    rows = s.item_days.between(since, until, container=container)
    return {"since": since.isoformat(), "until": until.isoformat(), **_summary(rows, since, until),
            "top": _items(rows), "searches": _searches(s.search_days.between(since, until, container=container))}


def platform(days: int = 30) -> dict[str, Any]:
    since, until = _days(days)
    s = store()
    rows = s.item_days.between(since, until)
    start = datetime.combine(since, time.min, tzinfo=timezone.utc)
    end = datetime.combine(until + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return {"since": since.isoformat(), "until": until.isoformat(), **_summary(rows, since, until),
            "top": _items(rows), "searches": _searches(s.search_days.between(since, until)),
            "traffic": s.events.traffic(start, end, None),
            "retention": s.events.retention(start, min(8, max(1, days // 7)))}


def export(what: str, days: int, offset: int, limit: int) -> dict[str, Any]:
    """Rolled-up rows for analysts: per thing per day, or per search per day. Never raw events."""
    since, until = _days(days)
    s = store()
    if what == "items":
        rows = s.item_days.between(since, until)
        shaped = [{"day": r.day.isoformat(), "place": str(r.container_id) if r.container_id else None,
                   "type": r.subject_type, "id": r.subject_id, "counts": r.counts, "visitors": r.visitors,
                   "revenue": str(r.revenue)} for r in rows]
    elif what == "searches":
        found = s.search_days.between(since, until)
        shaped = [{"day": r.day.isoformat(), "place": str(r.container_id) if r.container_id else None,
                   "query": r.query, "searches": r.searches, "zero_results": r.zero_results, "clicks": r.clicks}
                  for r in found]
    else:
        raise Invalid(fields={"what": "invalid_export"})
    page = shaped[offset:offset + limit]
    return {"rows": page, "next": offset + limit if len(shaped) > offset + limit else None}
