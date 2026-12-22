"""Contacts' records in Django."""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

NAMES = [f.name for f in fields(e.Contact)]


def _search(c: e.Contact) -> str:
    return " ".join([c.name.lower(), *c.emails, *c.phones, *(p.lstrip("+") for p in c.phones), *c.tags,
                     c.title.lower()])


class Contacts:
    def _out(self, row: Any) -> e.Contact | None:
        return e.Contact(**{k: getattr(row, k) for k in NAMES}) if row is not None else None

    def _all(self, rows: Any) -> list[e.Contact]:
        return [self._out(r) for r in rows]

    def get(self, contact_id: UUID) -> e.Contact | None:
        return self._out(m.Contact.objects.filter(id=contact_id).first())

    def locked(self, contact_id: UUID) -> e.Contact | None:
        return self._out(m.Contact.objects.select_for_update().filter(id=contact_id).first())

    def many(self, ids: Collection[UUID]) -> list[e.Contact]:
        return self._all(m.Contact.objects.filter(id__in=list(ids)).order_by("id"))

    def add(self, c: e.Contact) -> None:
        m.Contact.objects.create(**{k: getattr(c, k) for k in NAMES}, search=_search(c))

    def save(self, c: e.Contact) -> None:
        m.Contact.objects.filter(id=c.id).update(**{k: getattr(c, k) for k in NAMES if k != "id"}, search=_search(c))

    def page(self, place: UUID, after: str | None, limit: int, *, text: str = "", kind: str = "", tag: str = "",
             organisation: UUID | None = None, owner: UUID | None = None, archived: bool = False) -> list[e.Contact]:
        rows = m.Contact.objects.filter(container_id=place, archived=archived, merged_into_id__isnull=True)
        if text:
            for word in text.split()[:5]:
                rows = rows.filter(search__contains=word.lstrip("+"))
        if kind:
            rows = rows.filter(kind=kind)
        if tag:
            rows = rows.filter(tags__contains=[tag])
        if organisation is not None:
            rows = rows.filter(organisation_id=organisation)
        if owner is not None:
            rows = rows.filter(owner_id=owner)
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])

    def matching(self, place: UUID, *, emails: Collection[str] = (), phones: Collection[str] = (),
                 name: str = "", person: UUID | None = None) -> list[e.Contact]:
        wanted = Q()
        for address in emails:
            wanted |= Q(emails__contains=[address])
        for number in phones:
            wanted |= Q(phones__contains=[number])
        if name:
            wanted |= Q(name__iexact=name)
        if person is not None:
            wanted |= Q(person_id=person)
        if not wanted:
            return []
        rows = m.Contact.objects.filter(wanted, container_id=place, merged_into_id__isnull=True)
        return self._all(rows.order_by("id")[:20])

    def people_of(self, organisation: UUID) -> list[e.Contact]:
        return self._all(m.Contact.objects.filter(organisation_id=organisation).order_by("id"))

    def tags(self, place: UUID) -> dict[str, int]:
        counted: Counter[str] = Counter()
        rows = m.Contact.objects.filter(container_id=place, archived=False, merged_into_id__isnull=True)
        for found in rows.exclude(tags=[]).values_list("tags", flat=True).iterator():
            counted.update(found)
        return dict(sorted(counted.items()))

    def of_person(self, person: UUID) -> list[e.Contact]:
        return self._all(m.Contact.objects.filter(person_id=person).order_by("id"))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.contacts = Contacts()
