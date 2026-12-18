"""The Django store: authority's repositories on its own tables. Records cross into the application as the
domain's dataclasses, whose field names are the models' column names."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q

from siliconie.kernel import plugin

from ..application import ports
from ..application.ports import Store
from ..domain import entities as e
from . import models as m

LIVE = (e.ACTIVE, e.SUSPENDED)


def access_changed() -> None:
    ports.changed()
    transaction.on_commit(ports.changed)


class _Repository:
    model: Any
    entity: Any

    def _record(self, row: Any) -> Any:
        values = {}
        for f in fields(self.entity):
            v = getattr(row, f.name)
            values[f.name] = list(v) if isinstance(v, (list, tuple)) else v
        return self.entity(**values)

    def _one(self, rows: Any) -> Any:
        row = rows.first()
        return None if row is None else self._record(row)

    def _all(self, rows: Any) -> list[Any]:
        return [self._record(row) for row in rows]

    @staticmethod
    def _values(record: Any) -> dict[str, Any]:
        return {f.name: getattr(record, f.name) for f in fields(record) if f.name != "id"}

    def _insert(self, record: Any) -> bool:
        try:
            with transaction.atomic():
                self.model.objects.create(id=record.id, **self._values(record))
        except IntegrityError:
            return False
        return True

    def _update(self, record: Any) -> None:
        self.model.objects.filter(id=record.id).update(**self._values(record))


class Roles(_Repository):
    model, entity = m.Role, e.Role

    def get(self, role_id: UUID) -> e.Role | None:
        return self._one(m.Role.objects.filter(id=role_id))

    def many(self, ids: Iterable[UUID]) -> dict[UUID, e.Role]:
        return {r.id: r for r in self._all(m.Role.objects.filter(id__in=list(ids)))}

    def platform(self) -> list[e.Role]:
        return self._all(m.Role.objects.filter(container_id__isnull=True).order_by("code"))

    def of_container(self, container_id: UUID) -> list[e.Role]:
        return self._all(m.Role.objects.filter(container_id=container_id).order_by("code"))

    def by_code(self, code: str, container_ids: Iterable[UUID]) -> list[e.Role]:
        return self._all(m.Role.objects.filter(Q(container_id__isnull=True) | Q(container_id__in=list(container_ids)),
                                               code=code))

    def add(self, role: e.Role) -> bool:
        done = self._insert(role)
        if done:
            access_changed()
        return done

    def save(self, role: e.Role) -> None:
        self._update(role)
        access_changed()

    def delete(self, role_id: UUID) -> None:
        m.Role.objects.filter(id=role_id).delete()
        access_changed()


class Assignments(_Repository):
    model, entity = m.Assignment, e.Assignment

    def get(self, assignment_id: UUID) -> e.Assignment | None:
        return self._one(m.Assignment.objects.filter(id=assignment_id))

    def find(self, person_id: UUID, container_id: UUID, role_id: UUID) -> e.Assignment | None:
        return self._one(m.Assignment.objects.filter(person_id=person_id, container_id=container_id, role_id=role_id,
                                                     status__in=LIVE))

    def held(self, person_id: UUID, container_ids: Iterable[UUID]) -> list[e.Assignment]:
        return self._all(m.Assignment.objects.filter(person_id=person_id, container_id__in=list(container_ids),
                                                     status__in=LIVE))

    def of_container(self, container_id: UUID, after: str | None, limit: int, *, person_id: UUID | None = None,
                     role_id: UUID | None = None) -> list[e.Assignment]:
        rows = m.Assignment.objects.filter(container_id=container_id, status__in=LIVE)
        if person_id is not None:
            rows = rows.filter(person_id=person_id)
        if role_id is not None:
            rows = rows.filter(role_id=role_id)
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])

    def of_person(self, person_id: UUID) -> list[e.Assignment]:
        return self._all(m.Assignment.objects.filter(person_id=person_id).order_by("created_at"))

    def of_role(self, role_id: UUID, container_id: UUID) -> list[e.Assignment]:
        return self._all(m.Assignment.objects.filter(role_id=role_id, container_id=container_id, status__in=LIVE))

    def uses_role(self, role_id: UUID) -> bool:
        return m.Assignment.objects.filter(role_id=role_id, status__in=LIVE).exists()

    def due(self, now: datetime, limit: int) -> list[e.Assignment]:
        return self._all(m.Assignment.objects.filter(status=e.ACTIVE, effective_until__lte=now)
                         .order_by("effective_until")[:limit])

    def add(self, assignment: e.Assignment) -> None:
        m.Assignment.objects.create(id=assignment.id, **self._values(assignment))
        access_changed()

    def save(self, assignment: e.Assignment) -> None:
        self._update(assignment)
        access_changed()


class Relationships(_Repository):
    model, entity = m.Relationship, e.Relationship

    def get(self, resource: str, resource_id: str) -> e.Relationship | None:
        return self._one(m.Relationship.objects.filter(resource=resource, resource_id=resource_id))

    def many(self, ids: Iterable[UUID]) -> list[e.Relationship]:
        return self._all(m.Relationship.objects.filter(id__in=list(ids)))

    def add(self, relationship: e.Relationship) -> bool:
        return self._insert(relationship)

    def save(self, relationship: e.Relationship) -> None:
        self._update(relationship)

    def delete(self, resource: str, resource_id: str) -> None:
        m.Relationship.objects.filter(parent_resource=resource, parent_id=resource_id).update(
            parent_resource="", parent_id="")
        m.Relationship.objects.filter(resource=resource, resource_id=resource_id).delete()

    def owned(self, person_id: UUID, container_ids: Iterable[UUID], limit: int) -> list[e.Relationship]:
        rows = m.Relationship.objects.filter(owner_id=person_id, status=e.OWNED, container_id__in=list(container_ids))
        return self._all(rows.order_by("id")[:limit])

    def children(self, parents: Iterable[tuple[str, str]], container_ids: Iterable[UUID],
                 limit: int) -> list[e.Relationship]:
        which = Q(pk__in=[])
        for resource, resource_id in parents:
            which |= Q(parent_resource=resource, parent_id=resource_id)
        rows = m.Relationship.objects.filter(which, container_id__in=list(container_ids))
        return self._all(rows.order_by("id")[:limit])

    def involving(self, person_id: UUID, container_id: UUID | None) -> list[e.Relationship]:
        linked = m.Link.objects.filter(subject_kind=e.PERSON, subject_id=str(person_id)).values("record_id")
        rows = m.Relationship.objects.filter(Q(owner_id=person_id) | Q(id__in=linked))
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        return self._all(rows.order_by("created_at"))

    def of_container(self, container_id: UUID, after: str | None, limit: int, *, status: str = "",
                     resource: str = "") -> list[e.Relationship]:
        rows = m.Relationship.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        if resource:
            rows = rows.filter(resource=resource)
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])


class Links(_Repository):
    model, entity = m.Link, e.Link

    def add(self, link: e.Link) -> bool:
        return self._insert(link)

    def find(self, record_id: UUID, relation: str, kind: str, subject: str) -> e.Link | None:
        return self._one(m.Link.objects.filter(record_id=record_id, relation=relation, subject_kind=kind,
                                               subject_id=subject))

    def get(self, link_id: UUID) -> e.Link | None:
        return self._one(m.Link.objects.filter(id=link_id))

    def delete(self, link_id: UUID) -> None:
        m.Link.objects.filter(id=link_id).delete()

    def of_record(self, record_id: UUID) -> list[e.Link]:
        return self._all(m.Link.objects.filter(record_id=record_id).order_by("created_at", "id"))

    def held(self, person_id: UUID, roles: dict[UUID, set[str]], member_of: Iterable[UUID],
             container_ids: Iterable[UUID], limit: int) -> list[e.Link]:
        who = Q(subject_kind=e.PERSON, subject_id=str(person_id))
        member_of = [str(c) for c in member_of]
        if member_of:
            who |= Q(subject_kind=e.MEMBERS, subject_id__in=member_of)
        for container_id, codes in roles.items():
            if codes:
                who |= Q(subject_kind=e.ROLE, subject_id__in=sorted(codes), container_id=container_id)
        rows = m.Link.objects.filter(who, container_id__in=list(container_ids))
        return self._all(rows.order_by("id")[:limit])

    def of_person(self, person_id: UUID, container_id: UUID | None) -> list[e.Link]:
        rows = m.Link.objects.filter(subject_kind=e.PERSON, subject_id=str(person_id))
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        return self._all(rows.order_by("created_at", "id"))

    def remove_person(self, person_id: UUID, container_id: UUID | None) -> int:
        rows = m.Link.objects.filter(subject_kind=e.PERSON, subject_id=str(person_id))
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        return rows.delete()[0]


class EntitlementStore(_Repository):
    model, entity = m.Entitlements, e.Entitlements

    def get(self, container_id: UUID) -> e.Entitlements | None:
        return self._one(m.Entitlements.objects.filter(container_id=container_id))

    def many(self, container_ids: Iterable[UUID]) -> list[e.Entitlements]:
        return self._all(m.Entitlements.objects.filter(container_id__in=list(container_ids)))

    def put(self, entitlements: e.Entitlements) -> None:
        m.Entitlements.objects.update_or_create(container_id=entitlements.container_id,
                                                defaults={"keys": entitlements.keys,
                                                          "changed_at": entitlements.changed_at})


class Crossings(_Repository):
    model, entity = m.Crossing, e.Crossing

    def add(self, crossing: e.Crossing) -> None:
        m.Crossing.objects.create(id=crossing.id, **self._values(crossing))
        access_changed()

    def get(self, crossing_id: UUID) -> e.Crossing | None:
        return self._one(m.Crossing.objects.filter(id=crossing_id))

    def save(self, crossing: e.Crossing) -> None:
        self._update(crossing)
        access_changed()

    def open_for(self, person_id: UUID, container_id: UUID, now: datetime) -> list[e.Crossing]:
        return self._all(m.Crossing.objects.filter(person_id=person_id, container_id=container_id,
                                                   closed_at__isnull=True, until__gt=now))

    def of_container(self, container_id: UUID, limit: int) -> list[e.Crossing]:
        return self._all(m.Crossing.objects.filter(container_id=container_id).order_by("-opened_at")[:limit])

    def latest(self, limit: int, *, open_at: datetime | None = None,
               person_id: UUID | None = None) -> list[e.Crossing]:
        rows = m.Crossing.objects.all()
        if open_at is not None:
            rows = rows.filter(closed_at__isnull=True, until__gt=open_at)
        if person_id is not None:
            rows = rows.filter(person_id=person_id)
        return self._all(rows.order_by("-opened_at")[:limit])


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.roles = Roles()
        self.assignments = Assignments()
        self.relationships = Relationships()
        self.links = Links()
        self.entitlements = EntitlementStore()
        self.crossings = Crossings()
