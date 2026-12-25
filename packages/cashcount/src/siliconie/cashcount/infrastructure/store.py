"""Cash counts' records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _out(entity: Any, row: Any) -> Any:
    return entity(**{f.name: getattr(row, f.name) for f in fields(entity)}) if row is not None else None


def _values(item: Any) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item)}


class Sheets:
    def get(self, key: UUID) -> e.Sheet | None:
        return _out(e.Sheet, m.Sheet.objects.filter(id=key).first())

    def locked(self, key: UUID) -> e.Sheet | None:
        return _out(e.Sheet, m.Sheet.objects.select_for_update().filter(id=key).first())

    def add(self, item: e.Sheet) -> None:
        m.Sheet.objects.create(**_values(item))

    def save(self, item: e.Sheet) -> None:
        values = _values(item)
        values.pop("id")
        m.Sheet.objects.filter(id=item.id).update(**values)

    def of(self, place: UUID, *, status: str = "", since: date | None = None,
           until: date | None = None) -> list[e.Sheet]:
        rows = m.Sheet.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if since is not None:
            rows = rows.filter(counted_on__gte=since)
        if until is not None:
            rows = rows.filter(counted_on__lte=until)
        return [_out(e.Sheet, r) for r in rows.order_by("-counted_on", "-number")[:500]]

    def next_number(self, place: UUID, year: int) -> int:
        taken = m.Sheet.objects.select_for_update().filter(container_id=place, number__startswith=f"CS-{year}-")
        return taken.count() + 1


class Lines:
    def of(self, sheet: UUID) -> list[e.Line]:
        return [_out(e.Line, r) for r in m.Line.objects.filter(sheet_id=sheet).order_by("position", "id")]

    def replace(self, sheet: UUID, lines: list[e.Line]) -> None:
        m.Line.objects.filter(sheet_id=sheet).delete()
        m.Line.objects.bulk_create([m.Line(**_values(x)) for x in lines])


class Signoffs:
    def of(self, sheet: UUID) -> list[e.Signoff]:
        return [_out(e.Signoff, r) for r in m.Signoff.objects.filter(sheet_id=sheet).order_by("signed_at", "id")]

    def add(self, item: e.Signoff) -> None:
        m.Signoff.objects.create(**_values(item))

    def clear(self, sheet: UUID) -> None:
        m.Signoff.objects.filter(sheet_id=sheet).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.sheets = Sheets()
        self.lines = Lines()
        self.signoffs = Signoffs()
