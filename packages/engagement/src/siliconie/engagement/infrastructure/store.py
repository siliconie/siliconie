"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, ExpressionWrapper, F, FloatField, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


def _targets(targets: list[e.Target]) -> Q:
    q = Q(pk__in=[])
    by_type: dict[str, list[str]] = {}
    for t in targets:
        by_type.setdefault(t.type, []).append(t.id)
    for kind, ids in by_type.items():
        q |= Q(target_type=kind, target_id__in=ids)
    return q


def _newest(rows, before: str | None, limit: int):
    if before:
        rows = rows.filter(id__lt=before)
    return rows.order_by("-id")[:limit]


class _Kind:
    """Records of one kind of engagement."""

    model: Any
    entity: Any

    def add(self, item) -> None:
        self.model.objects.create(id=item.id, **_values(item))

    def get(self, item_id: UUID):
        row = self.model.objects.filter(id=item_id).first()
        return None if row is None else _record(self.entity, row)

    def save(self, item) -> None:
        self.model.objects.filter(id=item.id).update(**_values(item))

    def delete(self, ids: list[UUID]) -> None:
        if ids:
            self.model.objects.filter(id__in=ids).delete()

    def _all(self, rows) -> list:
        return [_record(self.entity, r) for r in rows]

    def _of(self, target: e.Target):
        return self.model.objects.filter(target_type=target.type, target_id=target.id)

    def mine(self, target: e.Target, person: UUID):
        row = self._of(target).filter(person_id=person).first()
        return None if row is None else _record(self.entity, row)

    def of_people(self, targets: list[e.Target], person: UUID) -> list:
        if not targets:
            return []
        return self._all(self.model.objects.filter(_targets(targets), person_id=person))

    def by_person(self, person: UUID, before: str | None, limit: int) -> list:
        return self._all(_newest(self.model.objects.filter(person_id=person), before, limit))

    def all_by(self, person: UUID) -> list:
        return self._all(self.model.objects.filter(person_id=person).order_by("id"))


class Reactions(_Kind):
    model, entity = m.Reaction, e.Reaction

    def mine(self, target: e.Target, person: UUID) -> list[e.Reaction]:  # type: ignore[override]
        return self._all(self._of(target).filter(person_id=person).order_by("id"))

    def page(self, target: e.Target, before: str | None, limit: int, *, key: str = "") -> list[e.Reaction]:
        rows = self._of(target)
        if key:
            kind, _, value = key.partition(":")
            rows = rows.filter(kind=kind, value=value)
        return self._all(_newest(rows, before, limit))


class Ratings(_Kind):
    model, entity = m.Rating, e.Rating

    def page(self, target: e.Target, before: str | None, limit: int, *, reviews_only: bool = True,
             hidden_too: bool = False) -> list[e.Rating]:
        rows = self._of(target)
        if reviews_only:
            rows = rows.exclude(review="")
        if not hidden_too:
            rows = rows.filter(hidden=False)
        return self._all(_newest(rows, before, limit))

    def shown(self, target: e.Target) -> list[e.Rating]:
        return self._all(self._of(target).filter(hidden=False).exclude(criteria={}))


class Bookmarks(_Kind):
    model, entity = m.Bookmark, e.Bookmark

    def by_person(self, person: UUID, before: str | None, limit: int, *,  # type: ignore[override]
                  collection: str | None = None, target_type: str = "") -> list[e.Bookmark]:
        rows = m.Bookmark.objects.filter(person_id=person)
        if collection is not None:
            rows = rows.filter(collection=collection)
        if target_type:
            rows = rows.filter(target_type=target_type)
        return self._all(_newest(rows, before, limit))

    def collections(self, person: UUID) -> list[tuple[str, int]]:
        rows = (m.Bookmark.objects.filter(person_id=person).values("collection").annotate(n=Count("id"))
                .order_by("collection"))
        return [(r["collection"], r["n"]) for r in rows]


class Follows(_Kind):
    model, entity = m.Follow, e.Follow

    def followers(self, target: e.Target, limit: int) -> list[UUID]:
        return list(self._of(target).order_by("id").values_list("person_id", flat=True)[:limit])


class Shares(_Kind):
    model, entity = m.Share, e.Share


class Mentions(_Kind):
    model, entity = m.Mention, e.Mention

    def of_target(self, target: e.Target) -> list[e.Mention]:
        return self._all(self._of(target).order_by("id"))

    def of_person(self, person: UUID, before: str | None, limit: int) -> list[e.Mention]:
        return self._all(_newest(m.Mention.objects.filter(mentioned_id=person), before, limit))

    def all_by(self, person: UUID) -> list[e.Mention]:
        rows = m.Mention.objects.filter(Q(person_id=person) | Q(mentioned_id=person)).order_by("id")
        return self._all(rows)


class Reports(_Kind):
    model, entity = m.Report, e.Report

    def open_by(self, target: e.Target, person: UUID) -> e.Report | None:
        row = self._of(target).filter(reporter_id=person).exclude(status__in=e.CLOSED).first()
        return None if row is None else _record(e.Report, row)

    def page(self, before: str | None, limit: int, *, target: e.Target | None = None, container: UUID | None = None,
             reporter: UUID | None = None, status: str = "") -> list[e.Report]:
        rows = m.Report.objects.all()
        if target is not None:
            rows = rows.filter(target_type=target.type, target_id=target.id)
        if container is not None:
            rows = rows.filter(container_id=container)
        if reporter is not None:
            rows = rows.filter(reporter_id=reporter)
        if status:
            rows = rows.filter(status=status)
        return self._all(_newest(rows, before, limit))

    def all_by(self, person: UUID) -> list[e.Report]:
        return self._all(m.Report.objects.filter(reporter_id=person).order_by("id"))


_COUNTER = [f.name for f in fields(e.Counter)]


def _counter(row: m.Counter) -> e.Counter:
    return e.Counter(**{n: getattr(row, n) for n in _COUNTER})


class Counters:
    def locked(self, target: e.Target, container_id: UUID) -> e.Counter:
        rows = m.Counter.objects.select_for_update().filter(target_type=target.type, target_id=target.id)
        row = rows.first()
        if row is None:
            try:
                with transaction.atomic():
                    m.Counter.objects.create(target_type=target.type, target_id=target.id, container_id=container_id)
            except IntegrityError:  # made by someone else at the same moment
                pass
            row = rows.first()
        return _counter(row)

    def save(self, item: e.Counter) -> None:
        values = {n: getattr(item, n) for n in _COUNTER if n not in ("target_type", "target_id")}
        m.Counter.objects.filter(target_type=item.target_type, target_id=item.target_id).update(**values)

    def of(self, targets: list[e.Target]) -> dict[e.Target, e.Counter]:
        if not targets:
            return {}
        return {e.Target(r.target_type, r.target_id): _counter(r)
                for r in m.Counter.objects.filter(_targets(targets))}

    def top(self, target_type: str, container: UUID | None, metric: str, limit: int) -> list[e.Counter]:
        rows = m.Counter.objects.filter(target_type=target_type)
        if container is not None:
            rows = rows.filter(container_id=container)
        if metric == "ratings":
            rows = rows.filter(ratings_count__gt=0).annotate(
                avg=ExpressionWrapper(F("ratings_sum") * 1.0 / F("ratings_count"), output_field=FloatField()))
            rows = rows.order_by("-avg", "-ratings_count", "id")
        else:
            field = "reactions_total" if metric == "reactions" else metric
            rows = rows.filter(**{f"{field}__gt": 0}).order_by(f"-{field}", "id")
        return [_counter(r) for r in rows[:limit]]


class StickerPacks(_Kind):
    model, entity = m.StickerPack, e.StickerPack

    def by_code(self, container_id: UUID, code: str) -> e.StickerPack | None:
        row = m.StickerPack.objects.filter(container_id=container_id, code=code).first()
        return None if row is None else _record(e.StickerPack, row)

    def of_places(self, containers: list[UUID], *, archived: bool = False) -> list[e.StickerPack]:
        rows = m.StickerPack.objects.filter(container_id__in=containers)
        if not archived:
            rows = rows.filter(status=e.ACTIVE)
        return self._all(rows.order_by("position", "name"))


class Stickers(_Kind):
    model, entity = m.Sticker, e.Sticker

    def of_packs(self, packs: list[UUID]) -> list[e.Sticker]:
        if not packs:
            return []
        return self._all(m.Sticker.objects.filter(pack_id__in=packs).order_by("position", "id"))


class Forgetting:
    def target(self, target: e.Target) -> int:
        gone = 0
        for model in (m.Reaction, m.Rating, m.Bookmark, m.Follow, m.Share, m.Mention, m.Report, m.Counter):
            n, _ = model.objects.filter(target_type=target.type, target_id=target.id).delete()
            gone += n
        return gone


@plugin("django", default=True)
class DjangoStore(Store):
    reactions = Reactions()
    ratings = Ratings()
    bookmarks = Bookmarks()
    follows = Follows()
    shares = Shares()
    mentions = Mentions()
    reports = Reports()
    counters = Counters()
    packs = StickerPacks()
    stickers = Stickers()
    forgetting = Forgetting()
