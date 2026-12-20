"""Merging's records in Django."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import on, plugin

from ..application.ports import Store, store
from ..domain import entities as e
from . import models as m


class Picks:
    def of(self, repository_id: UUID) -> list[e.Picked]:
        return [e.Picked(id=r.id, repository_id=r.repository_id, revision_id=r.revision_id, source_id=r.source_id,
                         items=[UUID(x) for x in r.items], created_at=r.created_at)
                for r in m.Picked.objects.filter(repository_id=repository_id).order_by("id")]

    def add(self, item: e.Picked) -> None:
        m.Picked.objects.create(id=item.id, repository_id=item.repository_id, revision_id=item.revision_id,
                                source_id=item.source_id, items=[str(x) for x in item.items],
                                created_at=item.created_at)

    def forget(self, repository_id: UUID) -> None:
        m.Picked.objects.filter(repository_id=repository_id).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.picks = Picks()


@on("versions.repository.removed")
def forget(ctx, data) -> None:
    """A repository deleted for good takes its notes here with it."""
    store().picks.forget(data.repository)


LISTENERS = [forget]
