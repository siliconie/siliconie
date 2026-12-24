"""Tasks' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from datetime import date
from typing import Any
from uuid import UUID

from django.db.models import Count, Max, Sum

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

    def remove(self, key: UUID) -> None:
        self.model.objects.filter(id=key).delete()


class Tasks(_Rows):
    def out(self, row: Any) -> Any:
        t = super().out(row)
        if t is not None:
            t.assignees = [UUID(str(p)) for p in t.assignees]
        return t

    def values(self, item: Any) -> dict[str, Any]:
        out = super().values(item)
        out["assignees"] = [str(p) for p in item.assignees]
        return out

    def _assign(self, item: e.Task) -> None:
        m.Assignment.objects.filter(task_id=item.id).exclude(person_id__in=item.assignees).delete()
        have = set(m.Assignment.objects.filter(task_id=item.id).values_list("person_id", flat=True))
        m.Assignment.objects.bulk_create([m.Assignment(task_id=item.id, person_id=p)
                                          for p in item.assignees if p not in have])

    def add(self, item: e.Task) -> None:
        m.Task.objects.create(**self.values(item))
        self._assign(item)

    def save(self, item: e.Task) -> None:
        values = self.values(item)
        values.pop("id")
        m.Task.objects.filter(id=item.id).update(**values)
        self._assign(item)

    def many(self, ids: Collection[UUID]) -> list[e.Task]:
        return self.all(m.Task.objects.filter(id__in=list(ids)).order_by("id"))

    def children(self, task_id: UUID) -> list[e.Task]:
        return self.all(m.Task.objects.filter(parent_id=task_id).order_by("position", "id"))

    def page(self, place: UUID, after: str | None, limit: int, *, scope_kind: str = "", scope_id: UUID | None = None,
             group_id: UUID | None = None, assignee: UUID | None = None, statuses: Collection[str] = (),
             parent: UUID | None = None, top: bool = False, due_before: date | None = None,
             tag: str = "") -> list[e.Task]:
        rows = m.Task.objects.filter(container_id=place)
        if scope_kind:
            rows = rows.filter(scope_kind=scope_kind, scope_id=scope_id)
        if group_id is not None:
            rows = rows.filter(group_id=group_id)
        if assignee is not None:
            rows = rows.filter(id__in=m.Assignment.objects.filter(person_id=assignee).values("task_id"))
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if parent is not None:
            rows = rows.filter(parent_id=parent)
        elif top:
            rows = rows.filter(parent_id=None)
        if due_before is not None:
            rows = rows.filter(due_on__lt=due_before)
        if tag:
            rows = rows.filter(tags__contains=[tag])
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def counts(self, place: UUID, scope_kind: str, scope_id: UUID) -> dict[str, int]:
        rows = m.Task.objects.filter(container_id=place, scope_kind=scope_kind, scope_id=scope_id)
        return {r["status"]: r["n"] for r in rows.values("status").annotate(n=Count("id"))}

    def ids_in(self, place: UUID, scope_kind: str, scope_id: UUID) -> list[UUID]:
        return list(m.Task.objects.filter(container_id=place, scope_kind=scope_kind, scope_id=scope_id)
                    .values_list("id", flat=True))

    def overdue(self, place: UUID, scope_kind: str, scope_id: UUID, today: date) -> int:
        return m.Task.objects.filter(container_id=place, scope_kind=scope_kind, scope_id=scope_id,
                                     status__in=list(e.OPEN), due_on__lt=today).count()

    def due_on(self, day: date) -> list[e.Task]:
        return self.all(m.Task.objects.filter(due_on=day, status__in=list(e.OPEN)))

    def everywhere(self, person: UUID) -> list[e.Task]:
        return self.all(m.Task.objects.filter(id__in=m.Assignment.objects.filter(person_id=person)
                                              .values("task_id")).order_by("id"))

    def last_position(self, place: UUID, scope_kind: str, scope_id: UUID | None, status: str) -> int:
        return m.Task.objects.filter(container_id=place, scope_kind=scope_kind, scope_id=scope_id,
                                     status=status).aggregate(n=Max("position"))["n"] or 0


class Links:
    def needs(self, task_id: UUID) -> list[UUID]:
        return list(m.Link.objects.filter(task_id=task_id).values_list("needs_id", flat=True))

    def needed_by(self, task_id: UUID) -> list[UUID]:
        return list(m.Link.objects.filter(needs_id=task_id).values_list("task_id", flat=True))

    def add(self, x: e.Link) -> None:
        m.Link.objects.create(id=x.id, task_id=x.task_id, needs_id=x.needs_id)

    def remove(self, task_id: UUID, needs_id: UUID) -> int:
        return m.Link.objects.filter(task_id=task_id, needs_id=needs_id).delete()[0]


class Entries(_Rows):
    def add(self, item: e.Entry) -> None:
        m.Entry.objects.create(**self.values(item))

    def page(self, place: UUID, after: str | None, limit: int, *, task: UUID | None = None,
             tasks: Collection[UUID] | None = None, person: UUID | None = None) -> list[e.Entry]:
        rows = m.Entry.objects.filter(container_id=place)
        if task is not None:
            rows = rows.filter(task_id=task)
        if tasks is not None:
            rows = rows.filter(task_id__in=list(tasks))
        if person is not None:
            rows = rows.filter(person_id=person)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def minutes(self, tasks: Collection[UUID]) -> int:
        return m.Entry.objects.filter(task_id__in=list(tasks)).aggregate(n=Sum("minutes"))["n"] or 0

    def everywhere(self, person: UUID) -> list[e.Entry]:
        return self.all(m.Entry.objects.filter(person_id=person).order_by("id"))

    def clear_notes(self, person: UUID) -> int:
        return m.Entry.objects.filter(person_id=person).exclude(note="").update(note="")


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.tasks = Tasks(m.Task, e.Task)
        self.links = Links()
        self.entries = Entries(m.Entry, e.Entry)
