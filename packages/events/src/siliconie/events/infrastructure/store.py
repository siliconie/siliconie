"""Events' records in Django."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Q, Sum

from siliconie.kernel import plugin

from ..application.ports import Store, now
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


class Events(_Rows):
    def page(self, place: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             visibilities: Collection[str] = (), upcoming: bool = False) -> list[e.Event]:
        rows = m.Event.objects.filter(container_id=place)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if visibilities:
            rows = rows.filter(visibility__in=list(visibilities))
        if upcoming:
            at = now()
            rows = rows.filter(Q(ends_at__gte=at) | Q(ends_at=None, starts_at__gte=at))
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])


class TicketTypes(_Rows):
    def of(self, event_id: UUID) -> list[e.TicketType]:
        return self.all(m.TicketType.objects.filter(event_id=event_id).order_by("position", "id"))


class Registrations(_Rows):
    def page(self, event_id: UUID, after: str | None, limit: int, *, statuses: Collection[str] = (),
             person: UUID | None = None) -> list[e.Registration]:
        rows = m.Registration.objects.filter(event_id=event_id)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        if person is not None:
            rows = rows.filter(person_id=person)
        if after:
            rows = rows.filter(id__lt=after)
        return self.all(rows.order_by("-id")[:limit])

    def of_event(self, event_id: UUID, statuses: Collection[str] = ()) -> list[e.Registration]:
        rows = m.Registration.objects.filter(event_id=event_id)
        if statuses:
            rows = rows.filter(status__in=list(statuses))
        return self.all(rows.order_by("id"))

    def of_person(self, place: UUID, person: UUID) -> list[e.Registration]:
        return self.all(m.Registration.objects.filter(container_id=place, person_id=person).order_by("-id"))

    def everywhere(self, person: UUID) -> list[e.Registration]:
        return self.all(m.Registration.objects.filter(person_id=person).order_by("id"))

    def taken(self, event_id: UUID, ticket_id: UUID | None = None) -> int:
        rows = m.Registration.objects.filter(event_id=event_id, status__in=[e.PENDING, e.CONFIRMED])
        if ticket_id is not None:
            rows = rows.filter(ticket_type_id=ticket_id)
        return rows.aggregate(n=Sum("seats"))["n"] or 0

    def mine(self, event_id: UUID, person: UUID, ticket_id: UUID) -> int:
        return m.Registration.objects.filter(event_id=event_id, person_id=person, ticket_type_id=ticket_id,
                                             status__in=[e.PENDING, e.CONFIRMED]).aggregate(n=Sum("seats"))["n"] or 0

    def stale(self, before: object) -> list[UUID]:
        return list(m.Registration.objects.filter(status=e.PENDING, created_at__lt=before).values_list("id",
                                                                                                        flat=True))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.events = Events(m.Event, e.Event)
        self.tickets = TicketTypes(m.TicketType, e.TicketType)
        self.registrations = Registrations(m.Registration, e.Registration)
