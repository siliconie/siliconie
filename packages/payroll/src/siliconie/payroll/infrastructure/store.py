"""Payroll's records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Rows:
    def __init__(self, model: Any, entity: Any) -> None:
        self.model, self.entity = model, entity
        self.names = [f.name for f in fields(entity)]

    def out(self, row: Any) -> Any:
        if row is None:
            return None
        values = {k: getattr(row, k) for k in self.names}
        if "people" in values:
            values["people"] = [UUID(str(p)) for p in values["people"]]
        return self.entity(**values)

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        out = {k: getattr(item, k) for k in self.names}
        if "people" in out:
            out["people"] = [str(p) for p in out["people"]]
        return out

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Deductions(_Rows):
    def of(self, place: UUID) -> list[e.Deduction]:
        return self.all(m.Deduction.objects.filter(container_id=place).order_by("position", "id"))


class Runs(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, statuses: Collection[str] = ()) -> list[e.Run]:
        rows = m.Run.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


class Payslips(_Rows):
    def locked(self, key: UUID) -> e.Payslip | None:
        return self.out(m.Payslip.objects.select_for_update().filter(id=key).first())

    def of_run(self, run: UUID) -> list[e.Payslip]:
        return self.all(m.Payslip.objects.filter(run_id=run).order_by("id"))

    def clear(self, run: UUID) -> None:
        m.Payslip.objects.filter(run_id=run).delete()

    def of_person(self, person: UUID, after: str | None, limit: int, runs: Collection[UUID]) -> list[e.Payslip]:
        rows = m.Payslip.objects.filter(person_id=person, run_id__in=list(runs))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def everywhere(self, person: UUID) -> list[e.Payslip]:
        return self.all(m.Payslip.objects.filter(person_id=person).order_by("id"))

    def runs_shown(self, person: UUID) -> list[UUID]:
        return list(m.Run.objects.filter(status__in=[e.APPROVED, e.PAID],
                                         id__in=m.Payslip.objects.filter(person_id=person).values("run_id"))
                    .values_list("id", flat=True))


class PayTos(_Rows):
    def find(self, place: UUID, person: UUID) -> e.PayTo | None:
        return self.out(m.PayTo.objects.filter(container_id=place, person_id=person).first())

    def of(self, place: UUID) -> list[e.PayTo]:
        return self.all(m.PayTo.objects.filter(container_id=place).order_by("id"))

    def everywhere(self, person: UUID) -> list[e.PayTo]:
        return self.all(m.PayTo.objects.filter(person_id=person).order_by("id"))

    def remove_all(self, person: UUID) -> int:
        return m.PayTo.objects.filter(person_id=person).delete()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    label = "Django"

    def __init__(self) -> None:
        self.deductions = Deductions(m.Deduction, e.Deduction)
        self.runs = Runs(m.Run, e.Run)
        self.payslips = Payslips(m.Payslip, e.Payslip)
        self.pay_to = PayTos(m.PayTo, e.PayTo)
