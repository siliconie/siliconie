"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


def _page(rows, before: str | None, limit: int):
    if before:
        rows = rows.filter(id__lt=before)
    return rows.order_by("-id")[:limit]


class _Simple:
    model: Any
    entity: Any

    def add(self, item) -> None:
        self.model.objects.create(id=item.id, **_values(item))

    def get(self, item_id: UUID):
        row = self.model.objects.filter(id=item_id).first()
        return None if row is None else _record(self.entity, row)

    def locked(self, item_id: UUID):
        row = self.model.objects.select_for_update().filter(id=item_id).first()
        return None if row is None else _record(self.entity, row)

    def save(self, item) -> None:
        self.model.objects.filter(id=item.id).update(**_values(item))

    def _all(self, rows) -> list:
        return [_record(self.entity, r) for r in rows]


class Inventories(_Simple):
    model, entity = m.Inventory, e.Inventory

    def delete(self, inventory_id: UUID) -> None:
        m.Category.objects.filter(inventory_id=inventory_id).delete()
        m.Inventory.objects.filter(id=inventory_id).delete()

    def of(self, container_id: UUID) -> list[e.Inventory]:
        return self._all(m.Inventory.objects.filter(container_id=container_id).order_by("-main", "position", "name"))


class Categories(_Simple):
    model, entity = m.Category, e.Category

    def delete(self, category_id: UUID) -> tuple[int, int]:
        row = m.Category.objects.filter(id=category_id).first()
        if row is None:
            return 0, 0
        children = m.Category.objects.filter(parent_id=category_id).update(parent_id=row.parent_id)
        items = m.Item.objects.filter(category_id=category_id).update(category_id=row.parent_id)
        row.delete()
        return children, items

    def of(self, container_id: UUID, inventory_id: UUID | None = None) -> list[e.Category]:
        rows = m.Category.objects.filter(container_id=container_id)
        if inventory_id is not None:
            rows = rows.filter(inventory_id=inventory_id)
        return self._all(rows.order_by("position", "name"))

    def counts(self, container_id: UUID) -> dict[UUID, int]:
        rows = (m.Item.objects.filter(container_id=container_id, category_id__isnull=False)
                .values("category_id").annotate(n=Count("id")))
        return {r["category_id"]: r["n"] for r in rows}


class Fields(_Simple):
    model, entity = m.Field, e.Field

    def delete(self, field_id: UUID) -> None:
        m.Field.objects.filter(id=field_id).delete()

    def of(self, container_id: UUID) -> list[e.Field]:
        return self._all(m.Field.objects.filter(container_id=container_id).order_by("position", "key"))


class Items(_Simple):
    model, entity = m.Item, e.Item

    def delete(self, item_id: UUID) -> None:
        variants = list(m.Variant.objects.filter(item_id=item_id).values_list("id", flat=True))
        m.PriceChange.objects.filter(variant_id__in=variants).delete()
        m.Batch.objects.filter(variant_id__in=variants).delete()
        m.Variant.objects.filter(item_id=item_id).delete()
        deliverables = list(m.Deliverable.objects.filter(item_id=item_id).values_list("id", flat=True))
        m.Key.objects.filter(deliverable_id__in=deliverables).delete()
        m.Deliverable.objects.filter(item_id=item_id).delete()
        m.Item.objects.filter(id=item_id).delete()

    def page(self, container_id: UUID, before: str | None, limit: int, *, inventory: UUID | None = None,
             category: UUID | None = None, status: str = "", kind: str = "", search: str = "",
             stock: str = "") -> list[e.Item]:
        rows = m.Item.objects.filter(container_id=container_id)
        if inventory is not None:
            rows = rows.filter(inventory_id=inventory)
        if category is not None:
            rows = rows.filter(category_id=category)
        if status:
            rows = rows.filter(status=status)
        if kind:
            rows = rows.filter(kind=kind)
        if search:
            matching = m.Variant.objects.filter(container_id=container_id).filter(
                Q(sku__iexact=search) | Q(barcode=search)).values("item_id")
            rows = rows.filter(Q(title__icontains=search) | Q(brand__icontains=search) | Q(id__in=matching))
        if stock in ("low", "out"):
            tracked = m.Variant.objects.filter(container_id=container_id, active=True)
            out = Q(on_hand__lte=0)
            low = Q(reorder_level__isnull=False, on_hand__lte=F("reorder_level"), on_hand__gt=0)
            rows = rows.filter(tracked=True, id__in=tracked.filter(out if stock == "out" else low).values("item_id"))
        return self._all(_page(rows, before, limit))

    def of_inventory(self, inventory_id: UUID) -> int:
        return m.Item.objects.filter(inventory_id=inventory_id).count()

    def in_category(self, category_id: UUID) -> int:
        return m.Item.objects.filter(category_id=category_id).count()

    def many(self, ids: list[UUID]) -> dict[UUID, e.Item]:
        return {r.id: _record(e.Item, r) for r in m.Item.objects.filter(id__in=ids)}

    def all_of(self, container_id: UUID, inventory: UUID | None = None) -> list[e.Item]:
        rows = m.Item.objects.filter(container_id=container_id)
        if inventory is not None:
            rows = rows.filter(inventory_id=inventory)
        return self._all(rows.order_by("title"))


class Variants(_Simple):
    model, entity = m.Variant, e.Variant

    def add(self, item: e.Variant) -> None:
        inventory = m.Item.objects.filter(id=item.item_id).values_list("inventory_id", flat=True).first()
        m.Variant.objects.create(id=item.id, inventory_id=inventory, **_values(item))

    def move(self, item_id: UUID, inventory_id: UUID) -> None:
        m.Variant.objects.filter(item_id=item_id).update(inventory_id=inventory_id)

    def delete(self, variant_id: UUID) -> None:
        m.PriceChange.objects.filter(variant_id=variant_id).delete()
        m.Batch.objects.filter(variant_id=variant_id).delete()
        m.Variant.objects.filter(id=variant_id).delete()

    def of(self, item_id: UUID) -> list[e.Variant]:
        return self._all(m.Variant.objects.filter(item_id=item_id).order_by("-default", "position", "id"))

    def of_items(self, item_ids: list[UUID]) -> dict[UUID, list[e.Variant]]:
        out: dict[UUID, list[e.Variant]] = {i: [] for i in item_ids}
        for r in m.Variant.objects.filter(item_id__in=item_ids).order_by("-default", "position", "id"):
            out[r.item_id].append(_record(e.Variant, r))
        return out

    def many(self, ids: list[UUID]) -> dict[UUID, e.Variant]:
        return {r.id: _record(e.Variant, r) for r in m.Variant.objects.filter(id__in=ids)}

    def sku_taken(self, inventory_id: UUID, sku: str, but: UUID | None = None) -> bool:
        rows = m.Variant.objects.filter(inventory_id=inventory_id, sku__iexact=sku)
        if but is not None:
            rows = rows.exclude(id=but)
        return rows.exists()

    def value(self, container_id: UUID) -> dict[str, dict[str, Decimal]]:
        out: dict[str, dict[str, Decimal]] = {}
        items = m.Item.objects.filter(container_id=container_id, tracked=True)
        currencies = dict(items.values_list("id", "currency"))
        for r in m.Variant.objects.filter(item_id__in=list(currencies), on_hand__gt=0):
            t = out.setdefault(currencies[r.item_id], {"cost": Decimal("0"), "price": Decimal("0"),
                                                      "uncosted": Decimal("0")})
            t["price"] += r.price * r.on_hand
            if r.cost is None:
                t["uncosted"] += r.on_hand
            else:
                t["cost"] += r.cost * r.on_hand
        return out

    def used_in_bundles(self, variant_id: UUID) -> bool:
        return m.Item.objects.filter(components__contains=[{"variant": str(variant_id)}]).exists()


class Prices:
    def add(self, x: e.PriceChange) -> None:
        m.PriceChange.objects.create(id=x.id, **_values(x))

    def of(self, variant_id: UUID, limit: int = 100) -> list[e.PriceChange]:
        return [_record(e.PriceChange, r) for r in m.PriceChange.objects.filter(variant_id=variant_id)
                .order_by("-at", "-id")[:limit]]

    def forget(self, person: UUID) -> int:
        return m.PriceChange.objects.filter(by=person).update(by=None)


class Movements:
    def add(self, x: e.Movement) -> None:
        m.Movement.objects.create(id=x.id, **_values(x))

    def page(self, variant_id: UUID, before: str | None, limit: int) -> list[e.Movement]:
        return [_record(e.Movement, r) for r in _page(m.Movement.objects.filter(variant_id=variant_id), before, limit)]

    def any_for(self, item_id: UUID) -> bool:
        return m.Movement.objects.filter(variant_id__in=m.Variant.objects.filter(item_id=item_id).values("id")
                                         ).exists()

    def by_reference(self, container_id: UUID, reference: str, kind: str) -> list[e.Movement]:
        return [_record(e.Movement, r) for r in m.Movement.objects.filter(
            container_id=container_id, reference=reference, kind=kind)]

    def forget(self, person: UUID) -> int:
        return m.Movement.objects.filter(by=person).update(by=None)


class Batches(_Simple):
    model, entity = m.Batch, e.Batch

    def of(self, variant_id: UUID) -> list[e.Batch]:
        return self._all(m.Batch.objects.filter(variant_id=variant_id).order_by("expiry_date", "created_at"))

    def find(self, variant_id: UUID, lot: str) -> e.Batch | None:
        row = m.Batch.objects.filter(variant_id=variant_id, lot=lot).first()
        return None if row is None else _record(e.Batch, row)

    def expiring(self, container_id: UUID, on_or_before: date) -> list[e.Batch]:
        return self._all(m.Batch.objects.filter(container_id=container_id, expiry_date__lte=on_or_before,
                                                on_hand__gt=0).order_by("expiry_date"))


class Bookings(_Simple):
    model, entity = m.Booking, e.Booking

    def of(self, container_id: UUID, reference: str) -> list[e.Booking]:
        return self._all(m.Booking.objects.select_for_update().filter(
            container_id=container_id, reference=reference).order_by("id"))

    def taken(self, item_id: UUID, start: datetime, end: datetime, at: datetime) -> list[e.Booking]:
        rows = m.Booking.objects.filter(item_id=item_id, starts_at__gte=start, starts_at__lt=end).filter(
            Q(status=e.BOOKED) | Q(status=e.HELD, expires_at__gt=at))
        return self._all(rows.order_by("starts_at"))

    def between(self, container_id: UUID, start: datetime, end: datetime) -> list[e.Booking]:
        return self._all(m.Booking.objects.filter(container_id=container_id, status=e.BOOKED,
                                                  starts_at__gte=start, starts_at__lt=end).order_by("starts_at"))


class Reservations(_Simple):
    model, entity = m.Reservation, e.Reservation

    def held(self, container_id: UUID, reference: str) -> list[e.Reservation]:
        return self._all(m.Reservation.objects.select_for_update().filter(
            container_id=container_id, reference=reference, status=e.HELD).order_by("id"))

    def of(self, container_id: UUID, reference: str) -> list[e.Reservation]:
        return self._all(m.Reservation.objects.filter(container_id=container_id, reference=reference).order_by("id"))

    def expired(self, at: datetime, limit: int) -> list[e.Reservation]:
        return self._all(m.Reservation.objects.filter(status=e.HELD, expires_at__lte=at).order_by("expires_at")
                         [:limit])


class Deliverables(_Simple):
    model, entity = m.Deliverable, e.Deliverable

    def delete(self, deliverable_id: UUID) -> None:
        m.Key.objects.filter(deliverable_id=deliverable_id, grant_id__isnull=True).delete()
        m.Deliverable.objects.filter(id=deliverable_id).delete()

    def of(self, item_id: UUID) -> list[e.Deliverable]:
        return self._all(m.Deliverable.objects.filter(item_id=item_id).order_by("position", "id"))


class Keys(_Simple):
    model, entity = m.Key, e.Key

    def add_many(self, keys: list[e.Key]) -> int:
        added = 0
        for k in keys:
            try:
                with transaction.atomic():
                    m.Key.objects.create(id=k.id, **_values(k))
                added += 1
            except IntegrityError:
                continue
        return added

    def take(self, deliverable_id: UUID) -> e.Key | None:
        row = (m.Key.objects.select_for_update(skip_locked=True)
               .filter(deliverable_id=deliverable_id, grant_id__isnull=True).order_by("created_at", "id").first())
        return None if row is None else _record(e.Key, row)

    def counts(self, deliverable_id: UUID) -> tuple[int, int]:
        rows = m.Key.objects.filter(deliverable_id=deliverable_id)
        given = rows.filter(grant_id__isnull=False).count()
        return rows.count() - given, given


class Grants(_Simple):
    model, entity = m.Grant, e.Grant

    def of_reference(self, container_id: UUID, reference: str) -> list[e.Grant]:
        return self._all(m.Grant.objects.filter(container_id=container_id, reference=reference).order_by("id"))

    def any_for(self, item_id: UUID) -> bool:
        return m.Grant.objects.filter(item_id=item_id).exists()

    def page(self, person: UUID, before: str | None, limit: int) -> list[e.Grant]:
        return self._all(_page(m.Grant.objects.filter(person=person, revoked=False), before, limit))

    def all_of(self, person: UUID) -> list[e.Grant]:
        return self._all(m.Grant.objects.filter(person=person).order_by("id"))

    def forget(self, person: UUID) -> int:
        return m.Grant.objects.filter(person=person).delete()[0]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.inventories, self.categories, self.fields, self.items = Inventories(), Categories(), Fields(), Items()
        self.variants, self.prices, self.movements, self.batches = Variants(), Prices(), Movements(), Batches()
        self.reservations, self.deliverables, self.keys, self.grants = (Reservations(), Deliverables(), Keys(),
                                                                       Grants())
        self.bookings = Bookings()
