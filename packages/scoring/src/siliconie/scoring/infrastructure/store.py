"""Scoring's records in Django. Criteria, values, scores and results are kept as JSON with decimals as text."""
from __future__ import annotations

from dataclasses import asdict, fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_S = [f.name for f in fields(e.Sheet)]
_E = [f.name for f in fields(e.Entry)]
_P = [f.name for f in fields(e.Scorer)]


def _plain(value: Any) -> Any:
    """Decimals as text, at any depth."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    return [_plain(v) for v in value] if isinstance(value, list) else value


def _criterion(d: dict[str, Any]) -> e.Criterion:
    return e.Criterion(**{**d, "weight": Decimal(d["weight"]), "max": Decimal(d["max"]),
                          "pass_mark": None if d["pass_mark"] is None else Decimal(d["pass_mark"])})


def _sheet(r: m.Sheet) -> e.Sheet:
    return e.Sheet(**{**{k: getattr(r, k) for k in _S}, "criteria": [_criterion(d) for d in r.criteria]})


def _sheet_values(item: e.Sheet) -> dict[str, Any]:
    return {**{k: getattr(item, k) for k in _S}, "criteria": [_plain(asdict(c)) for c in item.criteria],
            "results": _plain(item.results)}


def _entry(r: m.Entry) -> e.Entry:
    return e.Entry(**{**{k: getattr(r, k) for k in _E}, "values": {k: Decimal(v) for k, v in r.values.items()}})


def _entry_values(item: e.Entry) -> dict[str, Any]:
    return {**{k: getattr(item, k) for k in _E}, "values": _plain(item.values)}


def _scorer(r: m.Scorer) -> e.Scorer:
    marks = {UUID(x): {k: e.Mark(Decimal(d["points"]), d["comment"]) for k, d in given.items()}
             for x, given in r.marks.items()}
    return e.Scorer(**{**{k: getattr(r, k) for k in _P}, "marks": marks})


def _scorer_values(item: e.Scorer) -> dict[str, Any]:
    marks = {str(x): {k: {"points": str(v.points), "comment": v.comment} for k, v in given.items()}
             for x, given in item.marks.items()}
    return {**{k: getattr(item, k) for k in _P}, "marks": marks}


def _save(model: Any, values: dict[str, Any]) -> None:
    model.objects.filter(id=values["id"]).update(**{k: v for k, v in values.items() if k != "id"})


def _page(rows: Any, after: str | None, limit: int) -> list[e.Sheet]:
    return [_sheet(r) for r in (rows.filter(id__gt=after) if after else rows).order_by("id")[:limit]]


class Sheets:
    def get(self, sheet_id: UUID) -> e.Sheet | None:
        r = m.Sheet.objects.filter(id=sheet_id).first()
        return _sheet(r) if r else None

    def locked(self, sheet_id: UUID) -> e.Sheet | None:
        r = m.Sheet.objects.select_for_update().filter(id=sheet_id).first()
        return _sheet(r) if r else None

    def about(self, place: UUID, subject_type: str, subject_id: str) -> list[e.Sheet]:
        rows = m.Sheet.objects.filter(container_id=place, subject_type=subject_type, subject_id=subject_id)
        return [_sheet(r) for r in rows.order_by("id")]

    def page(self, place: UUID, status: str, after: str | None, limit: int) -> list[e.Sheet]:
        rows = m.Sheet.objects.filter(container_id=place)
        return _page(rows.filter(status=status) if status else rows, after, limit)

    def scored_by(self, place: UUID, person: UUID, after: str | None, limit: int) -> list[e.Sheet]:
        rows = m.Sheet.objects.filter(container_id=place, status=e.OPEN, scorers__person_id=person,
                                      scorers__status__in=[e.SCORING, e.SUBMITTED])
        return _page(rows, after, limit)

    def add(self, sheet: e.Sheet) -> None:
        m.Sheet.objects.create(**_sheet_values(sheet))

    def save(self, sheet: e.Sheet) -> None:
        _save(m.Sheet, _sheet_values(sheet))

    def remove(self, sheet_id: UUID) -> None:
        m.Sheet.objects.filter(id=sheet_id).delete()


class Entries:
    def of(self, sheet_id: UUID) -> list[e.Entry]:
        return [_entry(r) for r in m.Entry.objects.filter(sheet_id=sheet_id).order_by("position", "id")]

    def add(self, entry: e.Entry) -> None:
        m.Entry.objects.create(**_entry_values(entry))

    def save(self, entry: e.Entry) -> None:
        _save(m.Entry, _entry_values(entry))

    def remove(self, entry_id: UUID) -> None:
        m.Entry.objects.filter(id=entry_id).delete()


class Scorers:
    def of(self, sheet_id: UUID) -> list[e.Scorer]:
        return [_scorer(r) for r in m.Scorer.objects.filter(sheet_id=sheet_id).order_by("id")]

    def of_person(self, person: UUID) -> list[e.Scorer]:
        return [_scorer(r) for r in m.Scorer.objects.filter(person_id=person).order_by("id")]

    def add(self, scorer: e.Scorer) -> None:
        m.Scorer.objects.create(**_scorer_values(scorer))

    def save(self, scorer: e.Scorer) -> None:
        _save(m.Scorer, _scorer_values(scorer))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.sheets = Sheets()
        self.entries = Entries()
        self.scorers = Scorers()
