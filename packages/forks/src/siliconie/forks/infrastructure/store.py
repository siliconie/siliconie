"""Forks' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from siliconie.kernel import on, plugin

from ..application.ports import Store, store
from ..domain import entities as e
from . import models as m


class _Table:
    """Records of one entity, field for field."""

    model: Any
    entity: Any

    def __init_subclass__(cls) -> None:
        cls.names = [f.name for f in fields(cls.entity)]

    def _read(self, r: Any) -> Any:
        return self.entity(**{k: getattr(r, k) for k in self.names}) if r is not None else None

    def add(self, item: Any) -> None:
        self.model(**{k: getattr(item, k) for k in self.names}).save(force_insert=True)

    def of(self, fork_id: UUID) -> list[Any]:
        return [self._read(r) for r in self.model.objects.filter(fork_id=fork_id).order_by("-id")]


class Offers(_Table):
    model, entity = m.Offer, e.Offer

    def get(self, repository_id: UUID) -> e.Offer | None:
        return self._read(self.model.objects.filter(repository_id=repository_id).first())

    def put(self, item: e.Offer) -> None:
        self.model.objects.update_or_create(repository_id=item.repository_id, defaults={
            k: getattr(item, k) for k in self.names if k != "repository_id"})


class Forks(_Table):
    model, entity = m.Fork, e.Fork

    def get(self, key: UUID, *, lock: bool = False) -> e.Fork | None:
        rows = self.model.objects.select_for_update() if lock else self.model.objects
        return self._read(rows.filter(id=key).first())

    def copies(self, origin_id: UUID) -> int:
        return self.model.objects.filter(origin_id=origin_id).count()

    def kinds(self, container_id: UUID) -> list[str]:
        return list(self.model.objects.filter(container_id=container_id).order_by().values_list("kind", flat=True)
                    .distinct())

    def page(self, container_id: UUID, kinds: list[str], after: str | None, limit: int) -> list[e.Fork]:
        rows = self.model.objects.filter(container_id=container_id, kind__in=kinds)
        if after:
            rows = rows.filter(id__lt=after)
        return [self._read(r) for r in rows.order_by("-id")[:limit]]

    def forget_repository(self, repository_id: UUID) -> None:
        for model in (m.Import, m.Twin, m.Sent):
            model.objects.filter(fork_id=repository_id).delete()
        self.model.objects.filter(id=repository_id).delete()
        m.Offer.objects.filter(repository_id=repository_id).delete()


class Imports(_Table):
    model, entity = m.Import, e.Import


class Twins:
    def _pairs(self, fork_id: UUID, what: str, side: str, other: str, ids: list[UUID]) -> dict[UUID, UUID]:
        return dict(m.Twin.objects.filter(fork_id=fork_id, what=what, **{f"{side}__in": ids})
                    .values_list(side, other))

    def ours(self, fork_id: UUID, what: str, theirs: list[UUID]) -> dict[UUID, UUID]:
        return self._pairs(fork_id, what, "theirs", "ours", theirs)

    def theirs(self, fork_id: UUID, what: str, ours: list[UUID]) -> dict[UUID, UUID]:
        return self._pairs(fork_id, what, "ours", "theirs", ours)

    def add(self, fork_id: UUID, what: str, pairs: list[tuple[UUID, UUID]]) -> None:
        m.Twin.objects.bulk_create([m.Twin(fork_id=fork_id, what=what, theirs=a, ours=b) for a, b in pairs],
                                   batch_size=1000)


class Sents(_Table):
    model, entity = m.Sent, e.Sent

    def get(self, key: UUID) -> e.Sent | None:
        return self._read(self.model.objects.filter(id=key).first())

    def save(self, item: e.Sent) -> None:
        self.model.objects.filter(id=item.id).update(ours=item.ours, theirs=item.theirs)


class People:
    def export(self, person: UUID) -> list[dict[str, Any]]:
        made = [{"copied": r.origin_id, "copy": r.id, "created_at": r.created_at}
                for r in m.Fork.objects.filter(created_by=person).order_by("id")]
        sent = [{"sent_back": r.proposal_id, "from_copy": r.fork_id, "created_at": r.created_at}
                for r in m.Sent.objects.filter(person_id=person).order_by("id")]
        offered = [{"offered": r.repository_id, "updated_at": r.updated_at}
                   for r in m.Offer.objects.filter(updated_by=person).order_by("updated_at")]
        return [*made, *sent, *offered]

    def forget(self, person: UUID) -> int:
        return (m.Fork.objects.filter(created_by=person).update(created_by=None)
                + m.Sent.objects.filter(person_id=person).update(person_id=None)
                + m.Offer.objects.filter(updated_by=person).update(updated_by=None))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.offers, self.forks, self.imports = Offers(), Forks(), Imports()
        self.twins, self.sents, self.people = Twins(), Sents(), People()


@on("versions.repository.removed")
def forget(ctx: Any, data: Any) -> None:
    store().forks.forget_repository(data.repository)


LISTENERS = [forget]
