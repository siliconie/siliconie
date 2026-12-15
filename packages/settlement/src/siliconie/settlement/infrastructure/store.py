"""Settlement's records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_ENTRY = [f.name for f in fields(e.Entry)]
_PAYOUT = [f.name for f in fields(e.Payout) if f.name != "entries"]


def _entry(r: m.Entry) -> e.Entry:
    return e.Entry(**{k: getattr(r, k) for k in _ENTRY})


def _payout(r: m.Payout) -> e.Payout:
    return e.Payout(**{k: getattr(r, k) for k in _PAYOUT},
                    entries=list(m.Entry.objects.filter(payout_id=r.id).values_list("id", flat=True)))


def _either(place: UUID) -> Q:
    return Q(payer=place) | Q(payee=place)


class Entries:
    def add(self, item: e.Entry) -> bool:
        try:
            with transaction.atomic():
                m.Entry.objects.create(**{k: getattr(item, k) for k in _ENTRY})
            return True
        except IntegrityError:
            return False

    def open_between(self, a: UUID, b: UUID, currency: str) -> list[e.Entry]:
        rows = m.Entry.objects.select_for_update().filter(
            (Q(payer=a, payee=b) | Q(payer=b, payee=a)), currency=currency, payout__isnull=True)
        return [_entry(r) for r in rows.order_by("created_at", "id")]

    def open_of(self, place: UUID) -> list[e.Entry]:
        return [_entry(r) for r in m.Entry.objects.filter(_either(place), payout__isnull=True)]

    def of_source(self, source_type: str, source_id: str) -> list[e.Entry]:
        return [_entry(r) for r in m.Entry.objects.filter(source_type=source_type, source_id=source_id)]

    def delete(self, entry_id: UUID) -> None:
        m.Entry.objects.filter(id=entry_id).delete()

    def attach(self, entry_ids: list[UUID], payout_id: UUID | None) -> None:
        m.Entry.objects.filter(id__in=entry_ids).update(payout_id=payout_id)

    def page(self, place: UUID, other: UUID | None, after: str | None, limit: int) -> list[e.Entry]:
        rows = m.Entry.objects.filter(_either(place))
        if other is not None:
            rows = rows.filter(_either(other))
        if after:
            rows = rows.filter(id__lt=after)
        return [_entry(r) for r in rows.order_by("-id")[:limit]]


class Payouts:
    def get(self, payout_id: UUID) -> e.Payout | None:
        r = m.Payout.objects.filter(id=payout_id).first()
        return _payout(r) if r else None

    def by_payment(self, payment_id: UUID) -> e.Payout | None:
        r = m.Payout.objects.filter(payment_id=payment_id).first()
        return _payout(r) if r else None

    def add(self, item: e.Payout) -> None:
        m.Payout.objects.create(**{k: getattr(item, k) for k in _PAYOUT})

    def save(self, item: e.Payout) -> None:
        m.Payout.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _PAYOUT if k != "id"})

    def page(self, place: UUID, after: str | None, limit: int) -> list[e.Payout]:
        rows = m.Payout.objects.filter(_either(place))
        if after:
            rows = rows.filter(id__lt=after)
        return [_payout(r) for r in rows.order_by("-id")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.entries = Entries()
        self.payouts = Payouts()
