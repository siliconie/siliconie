"""Sharing's records in Django."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import connection
from django.db.models import F, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

Key = tuple[str, str]
NAMES = [f.name for f in fields(e.Share)]
KEPT = [k for k in NAMES if k not in ("id", "opens", "opened_at")]  # openings are counted, never written over


def _read(r: Any) -> e.Share | None:
    return e.Share(**{k: getattr(r, k) for k in NAMES}) if r is not None else None


def _page(rows: Any, status: str, now: datetime, after: str | None, limit: int) -> list[e.Share]:
    if status == e.REVOKED:
        rows = rows.filter(revoked_at__isnull=False)
    elif status:
        rows = rows.filter(revoked_at=None, **({"ends_at__gt": now} if status == e.LIVE else {"ends_at__lte": now}))
    if after:
        rows = rows.filter(id__gt=after)
    return [_read(r) for r in rows.order_by("id")[:limit]]


class Shares:
    def get(self, share_id: UUID, *, lock: bool = False) -> e.Share | None:
        rows = m.Share.objects.select_for_update() if lock else m.Share.objects
        return _read(rows.filter(id=share_id).first())

    def by_hash(self, token_hash: str) -> e.Share | None:
        return _read(m.Share.objects.filter(token_hash=token_hash).first())

    def add(self, item: e.Share) -> None:
        m.Share(**{k: getattr(item, k) for k in NAMES}).save(force_insert=True)

    def save(self, item: e.Share) -> None:
        m.Share.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in KEPT})

    def opened(self, share_id: UUID, now: datetime) -> None:
        m.Share.objects.filter(id=share_id).update(opens=F("opens") + 1, opened_at=now)

    def hold(self, key: Key) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"sharing:{key[0]}:{key[1]}"])

    def live(self, key: Key, now: datetime) -> int:
        return m.Share.objects.filter(subject_type=key[0], subject_id=key[1], revoked_at=None, ends_at__gt=now).count()

    def of(self, key: Key, *, status: str, now: datetime, after: str | None, limit: int) -> list[e.Share]:
        return _page(m.Share.objects.filter(subject_type=key[0], subject_id=key[1]), status, now, after, limit)

    def by(self, person: UUID, place: UUID, *, status: str, now: datetime, after: str | None, limit: int
           ) -> list[e.Share]:
        return _page(m.Share.objects.filter(created_by=person, container_id=place), status, now, after, limit)

    def within(self, place: UUID, *, status: str, now: datetime, after: str | None, limit: int) -> list[e.Share]:
        return _page(m.Share.objects.filter(container_id=place), status, now, after, limit)

    def forget(self, key: Key) -> int:
        return m.Share.objects.filter(subject_type=key[0], subject_id=key[1]).delete()[0]

    def forget_within(self, type_: str, within: str) -> int:
        return m.Share.objects.filter(subject_type=type_, within=within).delete()[0] if within else 0


class People:
    def export(self, person: UUID) -> list[dict]:
        rows = m.Share.objects.filter(Q(created_by=person) | Q(revoked_by=person)).order_by("id")
        return [{"share": str(r.id), "of": f"{r.subject_type}:{r.subject_id}", "note": r.note,
                 "made": r.created_by == person, "revoked": r.revoked_by == person,
                 "created_at": r.created_at.isoformat() if r.created_at else None,
                 "ends_at": r.ends_at.isoformat()} for r in rows]

    def forget(self, person: UUID) -> int:
        made = m.Share.objects.filter(created_by=person).update(created_by=None)
        revoked = m.Share.objects.filter(revoked_by=person).update(revoked_by=None)
        return made + revoked


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.shares = Shares()
        self.people = People()
