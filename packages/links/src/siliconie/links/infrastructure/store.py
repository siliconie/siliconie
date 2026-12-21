"""Links' records in Django."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import fields
from functools import reduce
from operator import or_
from typing import Any
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from ..domain.errors import Refused
from . import models as m

Key = tuple[str, str]
NAMES = [f.name for f in fields(e.Link)]


def _read(r: Any) -> e.Link | None:
    return e.Link(**{k: getattr(r, k) for k in NAMES}) if r is not None else None


def _touching(key: Key) -> Q:
    return Q(from_type=key[0], from_id=key[1]) | Q(to_type=key[0], to_id=key[1])


def _any_of(keys: list[Key], side: str) -> Q:
    by_type: dict[str, list[str]] = defaultdict(list)
    for t, i in keys:
        by_type[t].append(i)
    return reduce(or_, [Q(**{f"{side}_type": t, f"{side}_id__in": ids}) for t, ids in by_type.items()])


class Links:
    def get(self, link_id: UUID, *, lock: bool = False) -> e.Link | None:
        rows = m.Link.objects.select_for_update() if lock else m.Link.objects
        return _read(rows.filter(id=link_id).first())

    def add(self, item: e.Link) -> None:
        try:
            with transaction.atomic():
                m.Link(**{k: getattr(item, k) for k in NAMES}).save(force_insert=True)
        except IntegrityError:
            raise Refused("links_already") from None

    def save(self, item: e.Link) -> None:
        m.Link.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in NAMES if k != "id"})

    def remove(self, link_id: UUID) -> None:
        m.Link.objects.filter(id=link_id).delete()

    def of(self, key: Key, *, kinds: list[str], statuses: list[str], after: str | None, limit: int) -> list[e.Link]:
        rows = m.Link.objects.filter(_touching(key), status__in=statuses)
        if kinds:
            rows = rows.filter(kind__in=kinds)
        if after:
            rows = rows.filter(id__gt=after)
        return [_read(r) for r in rows.order_by("id")[:limit]]

    def around(self, keys: list[Key], *, kinds: list[str], statuses: list[str], limit: int) -> list[e.Link]:
        if not keys:
            return []
        rows = m.Link.objects.filter(_any_of(keys, "from") | _any_of(keys, "to"), status__in=statuses)
        if kinds:
            rows = rows.filter(kind__in=kinds)
        return [_read(r) for r in rows.order_by("id")[:limit]]

    def between(self, keys: list[Key], *, kinds: list[str], statuses: list[str], limit: int) -> list[e.Link]:
        if not keys:
            return []
        rows = m.Link.objects.filter(_any_of(keys, "from"), _any_of(keys, "to"), status__in=statuses)
        if kinds:
            rows = rows.filter(kind__in=kinds)
        return [_read(r) for r in rows.order_by("id")[:limit]]

    def hold(self, kind: str, keys: list[Key], *, whole: bool = False) -> None:
        # Always in this order, so that two people never wait for each other.
        names = [f"links:{kind}"] if whole else []
        names += [f"links:{t}:{i}" for t, i in sorted(set(keys))]
        with connection.cursor() as cursor:
            for name in names:
                cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [name])

    def standing(self, kind: str, source: Key, target: Key) -> str:
        rows = m.Link.objects.filter(kind=kind, from_type=source[0], from_id=source[1], to_type=target[0],
                                     to_id=target[1]).exclude(status=e.REJECTED)
        return rows.values_list("status", flat=True).first() or ""

    def onward(self, kind: str, keys: list[Key]) -> list[Key]:
        if not keys:
            return []
        rows = (m.Link.objects.filter(_any_of(keys, "from"), kind=kind, status=e.CONFIRMED)
                .values_list("to_type", "to_id"))
        return list(set(rows))

    def count_from(self, key: Key, status: str) -> int:
        return m.Link.objects.filter(from_type=key[0], from_id=key[1], status=status).count()

    def forget(self, key: Key) -> int:
        return m.Link.objects.filter(_touching(key)).delete()[0]

    def forget_within(self, type_: str, within: str) -> int:
        if not within:
            return 0
        rows = m.Link.objects.filter(Q(from_type=type_, from_within=within) | Q(to_type=type_, to_within=within))
        return rows.delete()[0]


class People:
    def export(self, person: UUID) -> list[dict]:
        rows = m.Link.objects.filter(Q(created_by=person) | Q(decided_by=person)).order_by("id")
        return [{"link": str(r.id), "kind": r.kind, "from": f"{r.from_type}:{r.from_id}",
                 "to": f"{r.to_type}:{r.to_id}", "status": r.status, "note": r.note,
                 "made": r.created_by == person, "decided": r.decided_by == person,
                 "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]

    def forget(self, person: UUID) -> int:
        made = m.Link.objects.filter(created_by=person).update(created_by=None)
        decided = m.Link.objects.filter(decided_by=person).update(decided_by=None)
        return made + decided


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.links = Links()
        self.people = People()
