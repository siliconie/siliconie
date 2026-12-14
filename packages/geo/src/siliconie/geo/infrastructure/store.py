"""Geo's records in Django."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _address(r: m.Address) -> e.SavedAddress:
    return e.SavedAddress(id=r.id, owner_id=r.owner_id, label=r.label, address=dict(r.value), default=r.default,
                          created_at=r.created_at, updated_at=r.updated_at)


def _values(x: e.SavedAddress) -> dict:
    return {"owner_id": x.owner_id, "label": x.label, "value": x.address, "default": x.default,
            "created_at": x.created_at, "updated_at": x.updated_at}


class Addresses:
    def get(self, address_id: UUID) -> e.SavedAddress | None:
        r = m.Address.objects.filter(id=address_id).first()
        return _address(r) if r else None

    def of(self, owner_id: UUID) -> list[e.SavedAddress]:
        return [_address(r) for r in m.Address.objects.filter(owner_id=owner_id)]

    def add(self, item: e.SavedAddress) -> None:
        m.Address.objects.create(id=item.id, **_values(item))

    def save(self, item: e.SavedAddress) -> None:
        m.Address.objects.filter(id=item.id).update(**_values(item))

    def remove(self, address_id: UUID) -> None:
        m.Address.objects.filter(id=address_id).delete()

    def clear_default(self, owner_id: UUID) -> None:
        m.Address.objects.filter(owner_id=owner_id, default=True).update(default=False)

    def remove_all(self, owner_id: UUID) -> int:
        return m.Address.objects.filter(owner_id=owner_id).delete()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.addresses = Addresses()
