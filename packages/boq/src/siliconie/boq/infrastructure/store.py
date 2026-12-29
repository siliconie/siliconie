"""Boq's records in Django. A version's lines, an offer's rates and a measurement's quantities are kept whole, as
JSON with decimals as text: they are read together and never change once frozen, submitted or finished."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_B = [f.name for f in fields(e.Bill)]
_L = [f.name for f in fields(e.Line) if f.name != "number"]
_V = [f.name for f in fields(e.Version)]
_O = [f.name for f in fields(e.Offer)]
_M = [f.name for f in fields(e.Measurement)]


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(value)


def _bill(r: m.Bill) -> e.Bill:
    return e.Bill(**{k: getattr(r, k) for k in _B})


def _line(r: m.Line) -> e.Line:
    return e.Line(**{k: getattr(r, k) for k in _L})


def _row(x: e.Line) -> m.Line:
    return m.Line(**{k: getattr(x, k) for k in _L})


def _frozen(x: e.Line) -> dict[str, Any]:
    return {"id": str(x.id), "parent": _text(x.parent_id), "position": x.position, "kind": x.kind,
            "number": x.number, "title": x.title, "description": x.description, "unit": x.unit,
            "quantity": _text(x.quantity), "rate": _text(x.rate), "provisional": x.provisional, "specs": x.specs,
            "code": x.code, "origin": x.origin, "workings": x.workings}


def _thawed(bill: UUID, d: dict[str, Any]) -> e.Line:
    return e.Line(id=UUID(d["id"]), bill_id=bill, parent_id=UUID(d["parent"]) if d["parent"] else None,
                  position=d["position"], kind=d["kind"], number=d["number"], title=d["title"],
                  description=d["description"], unit=d["unit"], quantity=_dec(d["quantity"]), rate=_dec(d["rate"]),
                  provisional=d["provisional"], specs=d["specs"],
                  # versions frozen before 0.1.1 have none of these
                  code=d.get("code", ""), origin=d.get("origin", ""), workings=d.get("workings", []))


def _version(r: m.Version) -> e.Version:
    values = {k: getattr(r, k) for k in _V}
    values["lines"] = [_thawed(r.bill_id, d) for d in r.lines]
    return e.Version(**values)


def _offer(r: m.Offer) -> e.Offer:
    values = {k: getattr(r, k) for k in _O}
    values["lines"] = [e.OfferLine(line=UUID(d["line"]), quantity=Decimal(d["quantity"]), rate=Decimal(d["rate"]),
                                   specs=d["specs"], note=d["note"], lead_days=d["lead_days"]) for d in r.lines]
    return e.Offer(**values)


def _offer_values(item: e.Offer) -> dict[str, Any]:
    values = {k: getattr(item, k) for k in _O}
    values["lines"] = [{"line": str(x.line), "quantity": str(x.quantity), "rate": str(x.rate), "specs": x.specs,
                        "note": x.note, "lead_days": x.lead_days} for x in item.lines]
    return values


def _measurement(r: m.Measurement) -> e.Measurement:
    values = {k: getattr(r, k) for k in _M}
    values["quantities"] = {UUID(k): Decimal(v) for k, v in r.quantities.items()}
    return e.Measurement(**values)


def _measurement_values(item: e.Measurement) -> dict[str, Any]:
    return {**{k: getattr(item, k) for k in _M}, "quantities": {str(k): str(v) for k, v in item.quantities.items()}}


class Bills:
    def get(self, bill_id: UUID) -> e.Bill | None:
        r = m.Bill.objects.filter(id=bill_id).first()
        return _bill(r) if r else None

    def locked(self, bill_id: UUID) -> e.Bill | None:
        r = m.Bill.objects.select_for_update().filter(id=bill_id).first()
        return _bill(r) if r else None

    def about(self, place: UUID, subject_type: str, subject_id: str) -> list[e.Bill]:
        rows = m.Bill.objects.filter(container_id=place, subject_type=subject_type, subject_id=subject_id)
        return [_bill(r) for r in rows.order_by("id")]

    def page(self, place: UUID, status: str, after: str | None, limit: int) -> list[e.Bill]:
        rows = m.Bill.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__gt=after)
        return [_bill(r) for r in rows.order_by("id")[:limit]]

    def add(self, item: e.Bill) -> None:
        m.Bill.objects.create(**{k: getattr(item, k) for k in _B})

    def save(self, item: e.Bill) -> None:
        m.Bill.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _B if k != "id"})

    def remove(self, bill_id: UUID) -> None:
        m.Line.objects.filter(bill_id=bill_id).delete()
        m.Bill.objects.filter(id=bill_id).delete()


class Lines:
    def of(self, bill_id: UUID) -> list[e.Line]:
        return [_line(r) for r in m.Line.objects.filter(bill_id=bill_id)]

    def add(self, items: list[e.Line]) -> None:
        m.Line.objects.bulk_create([_row(x) for x in items], batch_size=500)

    def save(self, items: list[e.Line]) -> None:
        if items:
            m.Line.objects.bulk_update([_row(x) for x in items], [k for k in _L if k not in ("id", "bill_id", "kind")],
                                       batch_size=500)

    def remove(self, ids: list[UUID]) -> None:
        m.Line.objects.filter(id__in=ids).delete()


class Versions:
    def get(self, version_id: UUID) -> e.Version | None:
        r = m.Version.objects.filter(id=version_id).first()
        return _version(r) if r else None

    def latest(self, bill_id: UUID) -> e.Version | None:
        r = m.Version.objects.filter(bill_id=bill_id).order_by("-number").first()
        return _version(r) if r else None

    def page(self, bill_id: UUID, after: str | None, limit: int) -> list[e.Version]:
        rows = m.Version.objects.filter(bill_id=bill_id)
        if after:
            rows = rows.filter(id__gt=after)
        return [_version(r) for r in rows.order_by("id")[:limit]]

    def add(self, item: e.Version) -> None:
        m.Version.objects.create(**{**{k: getattr(item, k) for k in _V}, "lines": [_frozen(x) for x in item.lines]})


class Offers:
    def get(self, offer_id: UUID) -> e.Offer | None:
        r = m.Offer.objects.filter(id=offer_id).first()
        return _offer(r) if r else None

    def locked(self, offer_id: UUID) -> e.Offer | None:
        r = m.Offer.objects.select_for_update().filter(id=offer_id).first()
        return _offer(r) if r else None

    def many(self, ids: list[UUID]) -> list[e.Offer]:
        return [_offer(r) for r in m.Offer.objects.filter(id__in=ids).order_by("id")]

    def revised(self, offer_id: UUID) -> e.Offer | None:
        r = m.Offer.objects.filter(revises=offer_id).first()
        return _offer(r) if r else None

    def add(self, item: e.Offer) -> None:
        m.Offer.objects.create(**_offer_values(item))

    def save(self, item: e.Offer) -> None:
        m.Offer.objects.filter(id=item.id).update(**{k: v for k, v in _offer_values(item).items() if k != "id"})

    def remove(self, offer_id: UUID) -> None:
        m.Offer.objects.filter(id=offer_id).delete()


class Measurements:
    def get(self, measurement_id: UUID) -> e.Measurement | None:
        r = m.Measurement.objects.filter(id=measurement_id).first()
        return _measurement(r) if r else None

    def locked(self, measurement_id: UUID) -> e.Measurement | None:
        r = m.Measurement.objects.select_for_update().filter(id=measurement_id).first()
        return _measurement(r) if r else None

    def last(self, bill_id: UUID, offer_id: UUID | None, status: str) -> e.Measurement | None:
        rows = m.Measurement.objects.filter(bill_id=bill_id, offer_id=offer_id, status=status)
        r = rows.order_by("-number").first()
        return _measurement(r) if r else None

    def page(self, bill_id: UUID, offer_id: UUID | None, after: str | None, limit: int) -> list[e.Measurement]:
        rows = m.Measurement.objects.filter(bill_id=bill_id)
        if offer_id:
            rows = rows.filter(offer_id=offer_id)
        if after:
            rows = rows.filter(id__gt=after)
        return [_measurement(r) for r in rows.order_by("id")[:limit]]

    def add(self, item: e.Measurement) -> None:
        m.Measurement.objects.create(**_measurement_values(item))

    def save(self, item: e.Measurement) -> None:
        m.Measurement.objects.filter(id=item.id).update(
            **{k: v for k, v in _measurement_values(item).items() if k != "id"})

    def remove(self, measurement_id: UUID) -> None:
        m.Measurement.objects.filter(id=measurement_id).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.bills = Bills()
        self.lines = Lines()
        self.versions = Versions()
        self.offers = Offers()
        self.measurements = Measurements()
