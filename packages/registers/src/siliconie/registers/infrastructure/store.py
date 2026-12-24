"""Registers' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import date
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
        return self.entity(**{k: getattr(row, k) for k in self.names}) if row is not None else None

    def all(self, rows: Any) -> list[Any]:
        return [self.out(r) for r in rows]

    def values(self, item: Any) -> dict[str, Any]:
        return {k: getattr(item, k) for k in self.names}

    def get(self, key: UUID) -> Any:
        return self.out(self.model.objects.filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)


class Registers(_Rows):
    def find(self, class_id: UUID, day: date, subject: UUID | None) -> e.Register | None:
        return self.out(m.Register.objects.filter(class_id=class_id, day=day, subject_id=subject).first())

    def of_class(self, class_id: UUID, start: date, end: date) -> list[e.Register]:
        return self.all(m.Register.objects.filter(class_id=class_id, day__gte=start, day__lte=end).order_by("day"))

    def any_for(self, class_id: UUID) -> bool:
        return m.Register.objects.filter(class_id=class_id).exists()


class Marks(_Rows):
    def of(self, register: UUID) -> list[e.Mark]:
        return self.all(m.Mark.objects.filter(register_id=register).order_by("id"))

    def of_registers(self, registers: Collection[UUID]) -> list[e.Mark]:
        return self.all(m.Mark.objects.filter(register_id__in=list(registers)))

    def of_student(self, student: UUID, start: date, end: date) -> list[tuple[e.Mark, e.Register]]:
        rows = m.Mark.objects.filter(student_id=student, register__day__gte=start, register__day__lte=end
                                     ).select_related("register").order_by("register__day", "id")
        reg = _Rows(m.Register, e.Register)
        return [(self.out(r), reg.out(r.register)) for r in rows]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.registers = Registers(m.Register, e.Register)
        self.marks = Marks(m.Mark, e.Mark)
