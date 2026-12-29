"""Bills of quantities for a place's staff (``manage``): writing them, freezing versions, measuring work."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import bills, measurements, versions
from ..application.ports import refusals
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

MANAGE = ["manage"]
READ, WRITE, MEASURE = "boq.read", "boq.write", "boq.measure"
PERMISSIONS = [READ, WRITE, MEASURE]


def _given(data: Any, *names: str) -> dict[str, Any]:
    return {k: getattr(data, k) for k in names if getattr(data, k) is not None}


@dataclass
class One:
    id: UUID


# -- bills ----------------------------------------------------------------------------------------------------------
@dataclass
class BillFilter(Page):
    status: str = ""  # active or archived; empty for all


@query("boq.bill.list", permission=READ, audiences=MANAGE)
def bill_list(ctx: Context, data: BillFilter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: bills.listed(ctx, data.status, after, limit), data, shapes.bill)


def _full(bill: e.Bill) -> dict[str, Any]:
    return shapes.full_bill(bill, bills.lines(bill))


@query("boq.bill.show", permission=READ, audiences=MANAGE)
def bill_show(ctx: Context, data: One) -> dict[str, Any]:
    """The bill with its lines in order, numbered, and its totals so far."""
    with refusals():
        return _full(bills.get(ctx, data.id))


@dataclass
class CreateBill:
    title: str
    reference: str = ""
    currency: str = "TZS"
    notes: str = ""
    show_workings: bool = False  # let people who price it see how the quantities were worked out


@command("boq.bill.create", permission=WRITE, audiences=MANAGE)
def bill_create(ctx: Context, data: CreateBill) -> dict[str, Any]:
    with refusals():
        return _full(bills.create(ctx, _given(data, "title", "reference", "currency", "notes", "show_workings")))


@dataclass
class UpdateBill:
    id: UUID
    title: str | None = None
    reference: str | None = None
    currency: str | None = None  # fixed once the bill was frozen
    notes: str | None = None
    status: str | None = None  # active or archived
    show_workings: bool | None = None  # for versions frozen from now on


@command("boq.bill.update", permission=WRITE, audiences=MANAGE)
def bill_update(ctx: Context, data: UpdateBill) -> dict[str, Any]:
    with refusals():
        return shapes.bill(bills.change(ctx, data.id, _given(data, "title", "reference", "currency", "notes",
                                                             "status", "show_workings")))


@dataclass
class CopyBill:
    id: UUID
    title: str = ""  # empty keeps the same title


@command("boq.bill.copy", permission=WRITE, audiences=MANAGE)
def bill_copy(ctx: Context, data: CopyBill) -> dict[str, Any]:
    """A new bill that starts with this one's lines."""
    with refusals():
        return _full(bills.copy(ctx, data.id, data.title))


@command("boq.bill.remove", permission=WRITE, audiences=MANAGE)
def bill_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete a bill that was never frozen. One that was is archived instead."""
    with refusals():
        bills.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class LoadRows:
    id: UUID
    rows: list[Any] = field(default_factory=list)


@command("boq.bill.load", permission=WRITE, audiences=MANAGE)
def bill_load(ctx: Context, data: LoadRows) -> dict[str, Any]:
    """Add many lines at the end, as from a spreadsheet: all or none. Each row has a ``kind`` (section or item) and a
    ``title``, and may have a ``code`` and an ``origin``; items also have ``unit``, ``quantity``, ``rate``,
    ``description``, ``provisional``, ``specs`` and ``workings``. A section's ``level`` is 1 at the top; items go in
    the section before them."""
    with refusals():
        return _full(bills.load(ctx, data.id, data.rows))


# -- lines ----------------------------------------------------------------------------------------------------------
LINE = ("code", "title", "description", "unit", "quantity", "rate", "provisional", "specs", "origin", "workings")


@dataclass
class AddLine:
    bill: UUID
    title: str
    kind: str = e.ITEM  # section or item
    section: UUID | None = None  # the section it goes in; none for the top
    after: UUID | None = None  # the line it follows there; none for last
    description: str = ""
    unit: str | None = None  # m3, kg, day, sum...
    quantity: str | None = None  # 0 for an item that is rate only
    rate: str | None = None  # the place's own estimate; never shown to people pricing the bill
    provisional: bool | None = None  # a sum the place sets, that every offer carries as it is
    specs: list[Any] | None = None  # {"key", "label", "op": eq/gte/lte/between/text, "value", "max", "required"}
    code: str | None = None  # its own reference on the bill, such as "A"
    origin: str | None = None  # what it is called where it came from; never shown to people pricing the bill
    workings: list[Any] | None = None  # how the quantity came about: {"values": {"Length": "12"}, "total": "12"}


def _line(bill: e.Bill, line: e.Line) -> dict[str, Any]:
    return shapes.one_line(bills.lines(bill), line.id)


@command("boq.line.add", permission=WRITE, audiences=MANAGE)
def line_add(ctx: Context, data: AddLine) -> dict[str, Any]:
    with refusals():
        return _line(*bills.add_line(ctx, data.bill, data.kind, _given(data, *LINE), section=data.section,
                                     after=data.after))


@dataclass
class UpdateLine:
    bill: UUID
    id: UUID
    title: str | None = None
    description: str | None = None
    unit: str | None = None
    quantity: str | None = None  # empty text clears it
    rate: str | None = None  # empty text clears it
    provisional: bool | None = None
    specs: list[Any] | None = None
    code: str | None = None
    origin: str | None = None
    workings: list[Any] | None = None


@command("boq.line.update", permission=WRITE, audiences=MANAGE)
def line_update(ctx: Context, data: UpdateLine) -> dict[str, Any]:
    with refusals():
        return _line(*bills.change_line(ctx, data.bill, data.id, _given(data, *LINE)))


@dataclass
class MoveLine:
    bill: UUID
    id: UUID
    section: UUID | None = None  # none for the top
    after: UUID | None = None  # none for first


@command("boq.line.move", permission=WRITE, audiences=MANAGE)
def line_move(ctx: Context, data: MoveLine) -> dict[str, Any]:
    with refusals():
        return _line(*bills.move_line(ctx, data.bill, data.id, data.section, data.after))


@dataclass
class OneLine:
    bill: UUID
    id: UUID


@command("boq.line.remove", permission=WRITE, audiences=MANAGE)
def line_remove(ctx: Context, data: OneLine) -> dict[str, Any]:
    """Take out a line; a section goes with everything in it. Frozen versions keep theirs."""
    with refusals():
        return shapes.total(bills.lines(bills.remove_line(ctx, data.bill, data.id)))


# -- versions -------------------------------------------------------------------------------------------------------
@dataclass
class Freeze:
    bill: UUID
    note: str = ""  # why this version, such as "Addendum 1: more steel"


@command("boq.version.freeze", permission=WRITE, audiences=MANAGE)
def version_freeze(ctx: Context, data: Freeze) -> dict[str, Any]:
    """Keep the bill as it is now, for offers and measurements to stand on. The bill itself may go on changing."""
    with refusals():
        return shapes.version(versions.freeze(ctx, data.bill, data.note))


@dataclass
class VersionFilter(Page):
    bill: UUID | None = None  # needed


@query("boq.version.list", permission=READ, audiences=MANAGE)
def version_list(ctx: Context, data: VersionFilter) -> dict[str, Any]:
    with refusals():
        return page_of(ctx, lambda after, limit: versions.listed(ctx, data.bill, after, limit), data,
                       lambda v: shapes.version(v, with_lines=False))


@dataclass
class ShowVersion:
    id: UUID
    blank: bool = False  # as people who are to price it see it: no rates but the provisional sums


@query("boq.version.show", permission=READ, audiences=MANAGE)
def version_show(ctx: Context, data: ShowVersion) -> dict[str, Any]:
    with refusals():
        return shapes.version(versions.get(ctx, data.id), blank=data.blank)


@dataclass
class Between:
    old: UUID
    new: UUID


@query("boq.version.changes", permission=READ, audiences=MANAGE)
def version_changes(ctx: Context, data: Between) -> dict[str, Any]:
    """What was added, changed and removed from one version of a bill to another."""
    with refusals():
        return {"items": [shapes.change(c) for c in versions.changes(ctx, data.old, data.new)]}


# -- measurements ---------------------------------------------------------------------------------------------------
def measured(ctx: Context, item: e.Measurement) -> dict[str, Any]:
    return shapes.full_measurement(item, versions.get(ctx, item.version_id), measurements.rates_of(item))


@dataclass
class MeasurementFilter(Page):
    bill: UUID | None = None  # needed
    offer: UUID | None = None


@query("boq.measurement.list", permission=READ, audiences=MANAGE)
def measurement_list(ctx: Context, data: MeasurementFilter) -> dict[str, Any]:
    with refusals():
        return page_of(ctx, lambda after, limit: measurements.listed(ctx, data.bill, data.offer, after, limit), data,
                       shapes.measurement)


@query("boq.measurement.show", permission=READ, audiences=MANAGE)
def measurement_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return measured(ctx, measurements.get(ctx, data.id))


@dataclass
class StartMeasurement:
    bill: UUID


@command("boq.measurement.start", permission=MEASURE, audiences=MANAGE)
def measurement_start(ctx: Context, data: StartMeasurement) -> dict[str, Any]:
    """Start measuring work against the bill's latest version, from where the last measurement ended. Work under an
    accepted offer is started by the package that keeps the contract."""
    with refusals():
        return measured(ctx, measurements.start(ctx, data.bill))


def _by_hand(ctx: Context, measurement_id: UUID) -> UUID:
    """Work under an accepted offer is measured through the package that keeps the contract."""
    if measurements.get(ctx, measurement_id).offer_id is not None:
        raise Refused("boq_measured_elsewhere")
    return measurement_id


@dataclass
class SetMeasurement:
    id: UUID
    quantities: dict[str, Any] | None = None  # line id -> done to date, not since last time
    measured_on: date | None = None
    note: str | None = None


@command("boq.measurement.set", permission=MEASURE, audiences=MANAGE)
def measurement_set(ctx: Context, data: SetMeasurement) -> dict[str, Any]:
    """Say how much of some lines is done to date; the others stay as they are."""
    with refusals():
        return measured(ctx, measurements.put(ctx, _by_hand(ctx, data.id), data.quantities, data.measured_on,
                                              data.note))


@dataclass
class FinishMeasurement:
    id: UUID
    allow_over: bool = False  # more was done than the bill has, and that is right


@command("boq.measurement.finish", permission=MEASURE, audiences=MANAGE)
def measurement_finish(ctx: Context, data: FinishMeasurement) -> dict[str, Any]:
    """It changes no more; a correction is the next measurement."""
    with refusals():
        return measured(ctx, measurements.finish(ctx, _by_hand(ctx, data.id), allow_over=data.allow_over))


@command("boq.measurement.remove", permission=MEASURE, audiences=MANAGE)
def measurement_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Drop a measurement not finished yet."""
    with refusals():
        measurements.remove(ctx, _by_hand(ctx, data.id))
    return {"removed": True}


OPERATIONS = [bill_list, bill_show, bill_create, bill_update, bill_copy, bill_remove, bill_load, line_add, line_update,
              line_move, line_remove, version_freeze, version_list, version_show, version_changes, measurement_list,
              measurement_show, measurement_start, measurement_set, measurement_finish, measurement_remove]
