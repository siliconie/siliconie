"""What other packages may use of boq. Errors are the kernel's (Invalid, NotFound, Conflict).

    from siliconie.boq.interface import api as boq

    bill = boq.create(ctx, {"title": "Classroom block"}, subject_type="tender.tender", subject_id=t.id)
    version = boq.freeze(ctx, bill["id"])
    boq.version(version["id"], blank=True)                          # what bidders see
    offer = boq.offer_start(version["id"], "tender.bid", bid.id)
    boq.offer_set(offer["id"], [{"line": ..., "rate": "1200"}])
    boq.offer_submit(offer["id"])
    boq.compare(version["id"], [offer["id"], ...])
    boq.measure(ctx, bill["id"], offer_id=offer["id"])              # work under the accepted offer

Boq does not know who an offer is from: the package calling decides who may make, see and compare offers."""
from __future__ import annotations

from datetime import date
from typing import Any

from siliconie.kernel import Context

from ..application import bills, measurements, offers, versions
from ..application.ports import refusals, store
from . import shapes
from .manage import measured


def create(ctx: Context, given: dict[str, Any], *, subject_type: str = "", subject_id: Any = "") -> dict[str, Any]:
    with refusals():
        return shapes.bill(bills.create(ctx, given, subject_type=subject_type, subject_id=subject_id))


def load(ctx: Context, bill_id: Any, rows: list[dict[str, Any]]) -> dict[str, Any]:
    with refusals():
        found = bills.load(ctx, bill_id, rows)
        return shapes.full_bill(found, bills.lines(found))


def bill(ctx: Context, bill_id: Any) -> dict[str, Any]:
    with refusals():
        found = bills.get(ctx, bill_id)
        return shapes.full_bill(found, bills.lines(found))


def about(ctx: Context, subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """The place's bills about something, oldest first."""
    return [shapes.bill(b) for b in store().bills.about(ctx.container.id, subject_type, str(subject_id))]


def freeze(ctx: Context, bill_id: Any, note: str = "") -> dict[str, Any]:
    with refusals():
        return shapes.version(versions.freeze(ctx, bill_id, note))


def version(version_id: Any, *, blank: bool) -> dict[str, Any]:
    """A version of any place. ``blank`` leaves out the owner's rates: say True for anyone who is to price it."""
    with refusals():
        return shapes.version(versions.get(None, version_id), blank=blank)


def offer_start(version_id: Any, subject_type: str, subject_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offers.start(version_id, subject_type, subject_id))


def offer_set(offer_id: Any, lines: list[dict[str, Any]], note: str | None = None) -> dict[str, Any]:
    """Replace a draft's rates: ``{"line", "rate", "quantity"?, "specs"?: {key: value}, "note"?, "lead_days"?}``."""
    with refusals():
        return shapes.offer(offers.put(offer_id, lines, note))


def offer_submit(offer_id: Any, *, partial: bool = False) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offers.submit(offer_id, partial=partial))


def offer_revise(offer_id: Any, lines: list[dict[str, Any]], note: str = "") -> dict[str, Any]:
    """Agreed new rates for some lines: a new submitted offer. The old one stays."""
    with refusals():
        return shapes.offer(offers.revise(offer_id, lines, note))


def offer_remove(offer_id: Any) -> None:
    with refusals():
        offers.remove(offer_id)


def offer(offer_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offers.get(offer_id))


def compare(version_id: Any, offer_ids: list[Any]) -> dict[str, Any]:
    with refusals():
        return shapes.comparison(*offers.compare(version_id, offer_ids))


def priced(version_id: Any, offer_id: Any) -> dict[str, Any]:
    """A version at the rates agreed in an offer, with its total. Lines added after the offer have the bill's.
    Both sides may see it, so the workings are there only if the bill shows them."""
    with refusals():
        return shapes.version(measurements.priced(version_id, offer_id), shared=True)


def may_follow(version_id: Any, offer_id: Any) -> None:
    """Refused when the version left out work already measured under the offer."""
    with refusals():
        measurements.may_follow(version_id, offer_id)


def measure(ctx: Context, bill_id: Any, *, offer_id: Any = None, version_id: Any = None) -> dict[str, Any]:
    """Start the next measurement, under an accepted offer or at the bill's own rates, on the latest version or the
    one named. Staff can read one under an offer; only these calls change it."""
    with refusals():
        return measured(ctx, measurements.start(ctx, bill_id, offer_id=offer_id, version_id=version_id))


def measure_remove(ctx: Context, measurement_id: Any) -> None:
    """Drop one not finished yet."""
    with refusals():
        measurements.remove(ctx, measurement_id)


def measure_set(ctx: Context, measurement_id: Any, quantities: dict[str, Any] | None = None,
                measured_on: date | None = None, note: str | None = None) -> dict[str, Any]:
    with refusals():
        return measured(ctx, measurements.put(ctx, measurement_id, quantities, measured_on, note))


def measure_finish(ctx: Context, measurement_id: Any, *, allow_over: bool = False) -> dict[str, Any]:
    with refusals():
        return measured(ctx, measurements.finish(ctx, measurement_id, allow_over=allow_over))


def measurement(ctx: Context, measurement_id: Any) -> dict[str, Any]:
    with refusals():
        return measured(ctx, measurements.get(ctx, measurement_id))
