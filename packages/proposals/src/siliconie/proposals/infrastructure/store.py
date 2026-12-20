"""Proposals' records in Django."""
from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction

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

    def _row(self, item: Any) -> Any:
        return self.model(**{k: getattr(item, k) for k in self.names})

    def add(self, item: Any) -> None:
        self._row(item).save(force_insert=True)

    def of(self, proposal_id: UUID) -> list[Any]:
        return [self._read(r) for r in self.model.objects.filter(proposal_id=proposal_id).order_by("id")]


class Proposals(_Table):
    model, entity = m.Proposal, e.Proposal

    def get(self, key: UUID, *, lock: bool = False) -> e.Proposal | None:
        rows = self.model.objects.select_for_update() if lock else self.model.objects
        return self._read(rows.filter(id=key).first())

    def number(self, repository_id: UUID) -> int:
        m.Count.objects.get_or_create(repository_id=repository_id)
        count = m.Count.objects.select_for_update().get(repository_id=repository_id)
        count.last += 1
        count.save()
        return count.last

    def live_on(self, branch_id: UUID) -> e.Proposal | None:
        return self._read(self.model.objects.filter(source_id=branch_id, status__in=e.LIVE).first())

    def kinds(self, container_id: UUID) -> list[str]:
        return list(self.model.objects.filter(container_id=container_id).order_by().values_list("kind", flat=True)
                    .distinct())

    def page(self, container_id: UUID, kinds: list[str], repository_id: UUID | None, statuses: list[str],
             author: UUID | None, drafts_of: UUID | None, after: str | None, limit: int) -> list[e.Proposal]:
        rows = self.model.objects.filter(container_id=container_id, kind__in=kinds, status__in=statuses)
        if repository_id is not None:
            rows = rows.filter(repository_id=repository_id)
        if author is not None:
            rows = rows.filter(author_id=author)
        if drafts_of is not None:
            rows = rows.exclude(status=e.DRAFT) | rows.filter(status=e.DRAFT, author_id=drafts_of)
        if after:
            rows = rows.filter(id__lt=after)
        return [self._read(r) for r in rows.order_by("-id")[:limit]]

    def add(self, item: e.Proposal) -> bool:
        try:
            with transaction.atomic():
                self._row(item).save(force_insert=True)
        except IntegrityError:
            return False
        return True

    def save(self, item: e.Proposal) -> None:
        self.model.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in self.names if k != "id"})

    def forget_repository(self, repository_id: UUID) -> None:
        mine = self.model.objects.filter(repository_id=repository_id)
        m.Review.objects.filter(proposal_id__in=mine.values("id")).delete()
        for model in (m.Acceptance, m.Credit, m.Count, m.Proposal):
            model.objects.filter(repository_id=repository_id).delete()


class Reviews(_Table):
    model, entity = m.Review, e.Review


class Acceptances(_Table):
    model, entity = m.Acceptance, e.Acceptance


class Credits(_Table):
    model, entity = m.Credit, e.Credit

    def of(self, repository_id: UUID, revision_id: UUID | None, after: str | None,  # type: ignore[override]
           limit: int) -> list[e.Credit]:
        rows = self.model.objects.filter(repository_id=repository_id)
        if revision_id is not None:
            rows = rows.filter(revision_id=revision_id)
        if after:
            rows = rows.filter(id__lt=after)
        return [self._read(r) for r in rows.order_by("-id")[:limit]]

    def add(self, items: list[e.Credit]) -> None:  # type: ignore[override]
        self.model.objects.bulk_create([self._row(x) for x in items])


class People:
    def export(self, person: UUID) -> list[dict[str, Any]]:
        made = [{"proposal": p.id, "repository": p.repository_id, "number": p.number, "title": p.title,
                 "description": p.description, "status": p.status, "created_at": p.created_at}
                for p in m.Proposal.objects.filter(author_id=person).order_by("id")]
        said = [{"reviewed": r.proposal_id, "verdict": r.verdict, "note": r.note, "created_at": r.created_at}
                for r in m.Review.objects.filter(person_id=person).order_by("id")]
        decided = [{"decided": p.id, "status": p.status, "note": p.note, "decided_at": p.decided_at}
                   for p in m.Proposal.objects.filter(decided_by=person).order_by("id")]
        took = [{"accepted": x.proposal_id, "revision": x.revision_id, "note": x.note, "created_at": x.created_at}
                for x in m.Acceptance.objects.filter(person_id=person).order_by("id")]
        credited = [{"credited": x.revision_id, "role": x.role, "created_at": x.created_at}
                    for x in m.Credit.objects.filter(person_id=person).order_by("id")]
        return [*made, *said, *decided, *took, *credited]

    def forget(self, person: UUID) -> int:
        return (m.Proposal.objects.filter(author_id=person).update(author_id=None)
                + m.Proposal.objects.filter(decided_by=person).update(decided_by=None)
                + sum(x.objects.filter(person_id=person).update(person_id=None)
                      for x in (m.Review, m.Acceptance, m.Credit)))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.proposals, self.reviews, self.acceptances = Proposals(), Reviews(), Acceptances()
        self.credits, self.people = Credits(), People()


@on("versions.repository.removed")
def forget(ctx: Any, data: Any) -> None:
    """A repository deleted for good takes its proposals with it."""
    store().proposals.forget_repository(data.repository)


LISTENERS = [forget]
