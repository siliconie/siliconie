"""Measuring work done against a bill: cumulative quantities, one measurement at a time, valued at agreed rates."""
from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import bills, offers, versions
from .events import MeasurementFinished
from .ports import as_uuid, now, store


def get(ctx: Context, measurement_id: Any, *, lock: bool = False) -> e.Measurement:
    kept = store().measurements
    key = as_uuid(measurement_id, "no_such_measurement")
    found = kept.locked(key) if lock else kept.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_measurement")
    return found


def listed(ctx: Context, bill_id: Any, offer_id: UUID | None, after: str | None, limit: int) -> list[e.Measurement]:
    return store().measurements.page(bills.get(ctx, bill_id).id, offer_id, after, limit)


def start(ctx: Context, bill_id: Any, *, offer_id: Any = None, version_id: Any = None) -> e.Measurement:
    """Start the next one from what the last finished one had, on the latest version or the one named. ``offer_id``
    names the accepted offer whose rates value the work."""
    s = store()
    bill = bills.get(ctx, bill_id, lock=True)  # one start at a time
    version = versions.get(ctx, version_id) if version_id else versions.latest(bill)
    if version.bill_id != bill.id:
        raise Refused("no_such_bill_version")
    offer = offers.get(offer_id) if offer_id else None
    if offer is not None:
        if offer.status != e.SUBMITTED:
            raise Refused("boq_offer_not_submitted")
        if versions.get(None, offer.version_id).bill_id != bill.id:
            raise Refused("boq_offer_other_bill")
    key = offer.id if offer else None
    if s.measurements.last(bill.id, key, e.DRAFT) is not None:
        raise Refused("boq_measurement_open")
    last = s.measurements.last(bill.id, key, e.FINAL)
    made = e.Measurement(id=new_id(), bill_id=bill.id, container_id=bill.container_id, version_id=version.id,
                         number=last.number + 1 if last else 1, offer_id=key, created_by=ctx.actor.id,
                         created_at=now())
    if last is not None:
        rules.still_there(version, last.quantities)
        made.quantities, made.previous = dict(last.quantities), last.value
        made.value = rules.value(version, made.quantities, _rates(version, offer))
    s.measurements.add(made)
    return made


def _rates(version: e.Version, offer: e.Offer | None) -> dict[UUID, Decimal]:
    on = None
    if offer is not None:
        on = version if offer.version_id == version.id else versions.get(None, offer.version_id)
    return rules.rates(version, offer, on)


def priced(version_id: Any, offer_id: Any) -> e.Version:
    """A version of the bill an accepted offer was made on, with the rates agreed: the offer's, and the bill's for
    lines added since."""
    version, offer = versions.get(None, version_id), offers.get(offer_id)
    if versions.get(None, offer.version_id).bill_id != version.bill_id:
        raise Refused("boq_offer_other_bill")
    at, items = _rates(version, offer), rules.items_of(version)
    total = rules.value(version, {k: x.quantity for k, x in items.items() if x.quantity is not None}, at)
    return replace(version, total=total, lines=[replace(x, rate=at[x.id]) if x.id in items else x
                                                for x in version.lines])


def may_follow(version_id: Any, offer_id: Any) -> None:
    """Refused when the version left out a line already measured under the offer."""
    version, key = versions.get(None, version_id), as_uuid(offer_id, "no_such_offer")
    for status in (e.FINAL, e.DRAFT):
        found = store().measurements.last(version.bill_id, key, status)
        if found is not None:
            rules.still_there(version, found.quantities)


def rates_of(item: e.Measurement) -> dict[UUID, Decimal]:
    return _rates(versions.get(None, item.version_id), offers.get(item.offer_id) if item.offer_id else None)


def _draft(ctx: Context, measurement_id: Any) -> e.Measurement:
    item = get(ctx, measurement_id, lock=True)
    if item.status != e.DRAFT:
        raise Refused("boq_measurement_final")
    return item


def put(ctx: Context, measurement_id: Any, quantities: dict[str, Any] | None = None,
        measured_on: date | None = None, note: str | None = None) -> e.Measurement:
    """Set quantities done to date for the lines given; the others stay as they are."""
    item = _draft(ctx, measurement_id)
    version = versions.get(ctx, item.version_id)
    if quantities is not None:
        said = rules.measured(version, quantities)
        item.quantities = {k: v for k, v in {**item.quantities, **said}.items() if v}
        item.value = rules.value(version, item.quantities, rates_of(item))
    if measured_on is not None:
        item.measured_on = measured_on
    if note is not None:
        item.note = rules.text(note, "note", 2000)
    store().measurements.save(item)
    return item


def finish(ctx: Context, measurement_id: Any, *, allow_over: bool = False) -> e.Measurement:
    """It changes no more. Lines measured beyond the bill stop it unless ``allow_over``."""
    item = _draft(ctx, measurement_id)
    version = versions.get(ctx, item.version_id)
    beyond = rules.over(version, item.quantities)
    if beyond and not allow_over:
        raise Refused("boq_over_measured", beyond)
    item.value = rules.value(version, item.quantities, rates_of(item))
    item.status, item.finished_at = e.FINAL, now()
    item.measured_on = item.measured_on or item.finished_at.date()
    store().measurements.save(item)
    ctx.emit(MeasurementFinished(measurement=item.id, bill=item.bill_id, container=item.container_id,
                                 offer=item.offer_id, number=item.number, value=str(item.value),
                                 previous=str(item.previous), currency=version.currency))
    return item


def remove(ctx: Context, measurement_id: Any) -> None:
    store().measurements.remove(_draft(ctx, measurement_id).id)
