"""How scoring's records are shown. Until a sheet is closed, scores are shown only to whoever gave them, and measured
values to nobody."""
from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity

from ..domain import entities as e
from ..domain import rules


def plain(value: Decimal | None) -> str | None:
    """A number without trailing zeros."""
    if value is None:
        return None
    out = f"{value:f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


def names(people: Iterable[UUID]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(people))  # at most a sheet's scorers
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def criterion(c: e.Criterion) -> dict[str, Any]:
    scored = c.kind == e.SCORED
    return {"key": c.key, "title": c.title, "guide": c.guide, "kind": c.kind, "weight": plain(c.weight),
            "max": plain(c.max) if scored else None, "pass_mark": plain(c.pass_mark)}


def sheet(s: e.Sheet) -> dict[str, Any]:
    return {"id": s.id, "title": s.title, "status": s.status, "criteria": [criterion(c) for c in s.criteria],
            "needed": s.needed, "pass_mark": plain(s.pass_mark), "tie_break": s.tie_break or None,
            "subject_type": s.subject_type or None, "subject_id": s.subject_id or None, "reason": s.reason,
            "created_at": s.created_at, "opened_at": s.opened_at, "finished_at": s.finished_at}


def entry(x: e.Entry, *, values: bool) -> dict[str, Any]:
    out = {"id": x.id, "label": x.label, "subject_id": x.subject_id or None, "excluded": x.excluded or None}
    return {**out, "values": {k: plain(v) for k, v in x.values.items()}} if values else out


def _marks(s: e.Scorer) -> dict[str, Any]:
    return {str(x): {k: {"points": plain(v.points), "comment": v.comment} for k, v in given.items()}
            for x, given in s.marks.items()}


def full(s: e.Sheet, entries: list[e.Entry], scorers: list[e.Scorer]) -> dict[str, Any]:
    """The sheet with how far everyone is. Values show while it is written and once it is closed; scores and results
    once it is closed."""
    closed, known = s.status == e.CLOSED, names(p.person_id for p in scorers)
    people = []
    for p in scorers:
        row = {"person": {"id": p.person_id, "name": known.get(p.person_id, "")}, "status": p.status,
               "reason": p.reason, "missing": rules.missing(s, entries, p) if p.counts else None,
               "submitted_at": p.submitted_at}
        people.append({**row, "marks": _marks(p)} if closed else row)
    unvalued = sum(1 for x in entries if not x.excluded for c in s.measured if c.key not in x.values)
    return {**sheet(s), "entries": [entry(x, values=closed or s.status == e.DRAFT) for x in entries],
            "values_missing": unvalued, "scorers": people, "results": results(s, entries) if closed else None}


def results(s: e.Sheet, entries: list[e.Entry]) -> list[dict[str, Any]]:
    by_id = {str(x.id): x for x in entries}
    return [{**r, "label": by_id[r["entry"]].label, "subject_id": by_id[r["entry"]].subject_id or None}
            for r in s.results]


def mine(s: e.Sheet, entries: list[e.Entry], me: e.Scorer) -> dict[str, Any]:
    """What a scorer works on: no values, and nobody else."""
    return {"id": s.id, "title": s.title, "status": s.status, "criteria": [criterion(c) for c in s.criteria],
            "entries": [entry(x, values=False) for x in entries], "my_status": me.status, "marks": _marks(me),
            "missing": rules.missing(s, entries, me), "submitted_at": me.submitted_at}
