"""Projects' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Q, Sum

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

    def locked(self, key: UUID) -> Any:
        return self.out(self.model.objects.select_for_update().filter(id=key).first())

    def add(self, item: Any) -> None:
        self.model.objects.create(**self.values(item))

    def save(self, item: Any) -> None:
        values = self.values(item)
        values.pop("id")
        self.model.objects.filter(id=item.id).update(**values)

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Projects(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             ids: Collection[UUID] | None = None) -> list[e.Project]:
        rows = m.Project.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if ids is not None:
            rows = rows.filter(id__in=list(ids))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


class Members(_Rows):
    def of(self, project_id: UUID) -> list[e.Member]:
        return self.all(m.Member.objects.filter(project_id=project_id).order_by("added_at", "id"))

    def find(self, project_id: UUID, person: UUID) -> e.Member | None:
        return self.out(m.Member.objects.filter(project_id=project_id, person_id=person).first())

    def projects_of(self, person: UUID) -> list[UUID]:
        return list(m.Member.objects.filter(person_id=person).values_list("project_id", flat=True))


class Milestones(_Rows):
    def of(self, project_id: UUID) -> list[e.Milestone]:
        return self.all(m.Milestone.objects.filter(project_id=project_id).order_by("position", "id"))


class Risks(_Rows):
    def of(self, project_id: UUID, statuses: Collection[str] = ()) -> list[e.Risk]:
        rows = m.Risk.objects.filter(project_id=project_id)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        return self.all(rows.order_by("-raised_at"))

    def clear_person(self, person: UUID) -> int:
        return m.Risk.objects.filter(Q(owner_id=person)).update(owner_id=None)


class Costs(_Rows):
    def page(self, project_id: UUID, after: str | None, limit: int) -> list[e.Cost]:
        rows = m.Cost.objects.filter(project_id=project_id)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def total(self, project_id: UUID) -> Decimal:
        return m.Cost.objects.filter(project_id=project_id).aggregate(n=Sum("amount"))["n"] or Decimal("0.00")


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.projects = Projects(m.Project, e.Project)
        self.members = Members(m.Member, e.Member)
        self.milestones = Milestones(m.Milestone, e.Milestone)
        self.risks = Risks(m.Risk, e.Risk)
        self.costs = Costs(m.Cost, e.Cost)
