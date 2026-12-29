"""Writing a bill: its details, and its sections and items in order. Every change to its lines holds the bill."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store

DETAILS = {"title": 200, "reference": 60, "notes": 4000}


def get(ctx: Context, bill_id: Any, *, lock: bool = False) -> e.Bill:
    bills = store().bills
    key = as_uuid(bill_id, "no_such_bill")
    bill = bills.locked(key) if lock else bills.get(key)
    if bill is None or bill.container_id != ctx.container.id:
        raise Refused("no_such_bill")
    return bill


def _open(ctx: Context, bill_id: Any) -> e.Bill:
    bill = get(ctx, bill_id, lock=True)
    if bill.status == e.ARCHIVED:
        raise Refused("boq_archived")
    return bill


def lines(bill: e.Bill) -> list[e.Line]:
    return rules.ordered(store().lines.of(bill.id))


def listed(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Bill]:
    return store().bills.page(ctx.container.id, status, after, limit)


def create(ctx: Context, given: dict[str, Any], *, subject_type: str = "", subject_id: Any = "") -> e.Bill:
    bill = e.Bill(id=new_id(), container_id=ctx.container.id, title="",
                  subject_type=rules.text(subject_type, "subject_type", 100),
                  subject_id=rules.text(subject_id, "subject_id", 100), created_by=ctx.actor.id, created_at=now())
    _details(bill, {"title": "", **given})
    store().bills.add(bill)
    return bill


def change(ctx: Context, bill_id: Any, given: dict[str, Any]) -> e.Bill:
    bill = get(ctx, bill_id, lock=True)
    if "status" in given:
        if given["status"] not in (e.ACTIVE, e.ARCHIVED):
            raise Rejected("status", "invalid_boq_status")
        bill.status = given["status"]
    if "currency" in given and bill.versions and rules.currency(given["currency"]) != bill.currency:
        raise Refused("boq_currency_fixed")
    _details(bill, given)
    store().bills.save(bill)
    return bill


def _details(bill: e.Bill, given: dict[str, Any]) -> None:
    for field, most in DETAILS.items():
        if field in given:
            setattr(bill, field, rules.text(given[field], field, most, required=field == "title"))
    if "show_workings" in given:
        if not isinstance(given["show_workings"], bool):
            raise Rejected("show_workings", "invalid")
        bill.show_workings = given["show_workings"]
    if "currency" in given:
        bill.currency = rules.currency(given["currency"])
    bill.updated_at = now()


def remove(ctx: Context, bill_id: Any) -> None:
    bill = get(ctx, bill_id, lock=True)
    if bill.versions:
        raise Refused("boq_has_versions")
    store().bills.remove(bill.id)


def copy(ctx: Context, bill_id: Any, title: str = "") -> e.Bill:
    """A new bill with the same lines as they are now, to start from."""
    source = get(ctx, bill_id)
    made = create(ctx, {"title": title or source.title, "currency": source.currency, "notes": source.notes,
                        "show_workings": source.show_workings})
    old = lines(source)
    ids = {x.id: new_id() for x in old}
    for x in old:
        x.id, x.bill_id, x.parent_id = ids[x.id], made.id, ids[x.parent_id] if x.parent_id else None
    store().lines.add(old)
    return made


# -- lines ----------------------------------------------------------------------------------------------------------
def _values(line: e.Line, given: dict[str, Any]) -> None:
    for field, most in (("code", 40), ("origin", 200), ("title", 2000), ("description", 4000), ("unit", 40)):
        if field in given:
            setattr(line, field, rules.text(given[field], field, most, required=field == "title"))
    if "quantity" in given:
        unsaid = given["quantity"] in (None, "")
        line.quantity = None if unsaid else rules.quantity(given["quantity"], zero=True)  # 0: rate only
    if "rate" in given:
        line.rate = None if given["rate"] in (None, "") else rules.rate(given["rate"])
    if "provisional" in given:
        if not isinstance(given["provisional"], bool):
            raise Rejected("provisional", "invalid")
        line.provisional = given["provisional"]
    if "specs" in given:
        line.specs = rules.specs(given["specs"] or [])
    if "workings" in given:
        line.workings = rules.workings(given["workings"] or [])
    rules.holds_together(line)


def _new(bill: e.Bill, kind: str, given: dict[str, Any]) -> e.Line:
    if kind not in (e.SECTION, e.ITEM):
        raise Rejected("kind", "invalid_boq_kind")
    line = e.Line(id=new_id(), bill_id=bill.id, kind=kind, title="")
    _values(line, {"title": "", **given})
    return line


def _find(rows: list[e.Line], line_id: Any) -> e.Line:
    key = as_uuid(line_id, "no_such_bill_line")
    for x in rows:
        if x.id == key:
            return x
    raise Refused("no_such_bill_line")


def _touch(bill: e.Bill) -> None:
    bill.updated_at = now()
    store().bills.save(bill)


def add_line(ctx: Context, bill_id: Any, kind: str, given: dict[str, Any], *, section: UUID | None = None,
             after: UUID | None = None) -> tuple[e.Bill, e.Line]:
    bill = _open(ctx, bill_id)
    rows = lines(bill)
    if len(rows) >= e.MAX_LINES:
        raise Rejected("kind", "too_many")
    line = _new(bill, kind, given)
    changed = rules.place(rows, line, section, after, first=False)
    store().lines.add([line])
    store().lines.save([x for x in changed if x is not line])
    _touch(bill)
    return bill, line


def change_line(ctx: Context, bill_id: Any, line_id: Any, given: dict[str, Any]) -> tuple[e.Bill, e.Line]:
    bill = _open(ctx, bill_id)
    line = _find(lines(bill), line_id)
    _values(line, given)
    store().lines.save([line])
    _touch(bill)
    return bill, line


def move_line(ctx: Context, bill_id: Any, line_id: Any, section: UUID | None, after: UUID | None
              ) -> tuple[e.Bill, e.Line]:
    """Into a section (or the top), after one of its lines, or first."""
    bill = _open(ctx, bill_id)
    rows = lines(bill)
    line = _find(rows, line_id)
    store().lines.save(rules.place(rows, line, section, after, first=after is None))
    _touch(bill)
    return bill, line


def remove_line(ctx: Context, bill_id: Any, line_id: Any) -> e.Bill:
    """Take out a line, and everything in it for a section. Frozen versions keep theirs."""
    bill = _open(ctx, bill_id)
    rows = lines(bill)
    store().lines.remove(list(rules.under(rows, _find(rows, line_id).id)))
    _touch(bill)
    return bill


def load(ctx: Context, bill_id: Any, rows: list[Any]) -> e.Bill:
    """Add many lines at the end at once, as from a spreadsheet: all of them or none. A section says its ``level``
    (1 is the top); items go in the section before them."""
    bill = _open(ctx, bill_id)
    have = lines(bill)
    if len(have) + len(rows) > e.MAX_LINES:
        raise Rejected("rows", "too_many")
    sections: list[e.Line] = []  # the open one at each level
    at: dict[UUID | None, int] = {None: max((x.position + 1 for x in have if x.parent_id is None), default=0)}
    made: list[e.Line] = []
    for n, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise Rejected(f"rows.{n}", "object_expected")
        try:
            line = _new(bill, row.get("kind") or e.ITEM, row)
            if line.kind == e.SECTION:
                sections = sections[:_level(row.get("level") or 1, len(sections)) - 1]
        except Rejected as exc:
            raise Rejected(f"rows.{n}.{exc.field}", exc.code) from None
        line.parent_id = sections[-1].id if sections else None
        line.position = at.get(line.parent_id, 0)
        at[line.parent_id] = line.position + 1
        if line.kind == e.SECTION:
            sections.append(line)
        made.append(line)
    store().lines.add(made)
    _touch(bill)
    return bill


def _level(value: Any, open_now: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= open_now + 1:
        raise Rejected("level", "invalid_boq_level")
    if value > e.MAX_DEPTH:
        raise Rejected("level", "boq_too_deep")
    return value
