"""A place's leave, for its HR people (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import book, requests
from ..application.ports import refusals, store, today
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, CONFIGURE = "leave.read", "leave.manage", "leave.configure"
PERMISSIONS = [READ, WRITE, CONFIGURE]


def _given(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


def _year(value: int | None) -> int:
    year = value or today().year
    if not 2000 <= year <= 2100:
        raise Rejected("year", "out_of_range")
    return year


@dataclass
class One:
    id: UUID


# -- kinds ----------------------------------------------------------------------------------------------------------
@dataclass
class KindFilter:
    archived: bool = False


@query("leave.kind.list", permission=READ, audiences=MANAGE)
def kind_list(ctx: Context, data: KindFilter) -> dict[str, Any]:
    return {"items": [shapes.kind(k) for k in store().kinds.of(ctx.container.id, archived=data.archived)]}


@dataclass
class KindDetails:
    name: str | None = None
    paid: bool | None = None
    days_a_year: Decimal | None = None  # each person's allowance, in halves
    carry_most: Decimal | None = None  # unused days that carry into the next year
    notice_days: int | None = None  # how far ahead it must be asked for
    may_go_below: bool | None = None  # a balance may go below zero, as for sick leave
    half_days: bool | None = None


@command("leave.kind.create", permission=CONFIGURE, audiences=MANAGE)
def kind_create(ctx: Context, data: KindDetails) -> dict[str, Any]:
    with refusals():
        return shapes.kind(book.create_kind(ctx, _given(data)))


@dataclass(kw_only=True)
class UpdateKind(KindDetails):
    id: UUID
    archived: bool | None = None


@command("leave.kind.update", permission=CONFIGURE, audiences=MANAGE)
def kind_update(ctx: Context, data: UpdateKind) -> dict[str, Any]:
    with refusals():
        return shapes.kind(book.change_kind(ctx, data.id, _given(data)))


# -- holidays -------------------------------------------------------------------------------------------------------
@dataclass
class Year:
    year: int | None = None


@query("leave.holiday.list", permission=READ, audiences=MANAGE)
def holiday_list(ctx: Context, data: Year) -> dict[str, Any]:
    with refusals():
        y = _year(data.year)
    return {"items": [shapes.holiday(h) for h in store().holidays.between(ctx.container.id, date(y, 1, 1),
                                                                         date(y, 12, 31))]}


@dataclass
class AddHoliday:
    day: date
    name: str


@command("leave.holiday.add", permission=CONFIGURE, audiences=MANAGE)
def holiday_add(ctx: Context, data: AddHoliday) -> dict[str, Any]:
    """A day off for everyone: it does not count in leave. Requests made before keep the days they counted."""
    with refusals():
        return shapes.holiday(book.add_holiday(ctx, data.day, data.name))


@command("leave.holiday.remove", permission=CONFIGURE, audiences=MANAGE)
def holiday_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        book.remove_holiday(ctx, data.id)
    return {"removed": True}


# -- balances -------------------------------------------------------------------------------------------------------
@dataclass
class Of:
    person: UUID
    year: int | None = None


@query("leave.balance.list", permission=READ, audiences=MANAGE)
def balance_list(ctx: Context, data: Of) -> dict[str, Any]:
    """A person's balance of each kind in a year: allowance, carried, adjustment, taken, waiting and available."""
    with refusals():
        return {"items": shapes.balances(ctx.container.id, data.person, _year(data.year))}


@dataclass
class SetBalance:
    person: UUID
    kind: UUID
    year: int | None = None
    allowance: Decimal | None = None
    carried: Decimal | None = None
    adjustment: Decimal | None = None  # may be below zero
    note: str | None = None


@command("leave.balance.set", permission=WRITE, audiences=MANAGE)
def balance_set(ctx: Context, data: SetBalance) -> dict[str, Any]:
    with refusals():
        y = _year(data.year)
        book.set_balance(ctx, data.person, data.kind, y, _given(data, ("person", "kind", "year")))
        return {"items": shapes.balances(ctx.container.id, data.person, y)}


@command("leave.year.close", permission=CONFIGURE, audiences=MANAGE)
def year_close(ctx: Context, data: Year) -> dict[str, Any]:
    """Carry what each person has left, up to each kind's most, into the next year. Run again, it sets the same."""
    with refusals():
        return {"carried": book.close_year(ctx, _year(data.year))}


# -- requests -------------------------------------------------------------------------------------------------------
@dataclass
class RequestFilter(Page):
    status: str = ""  # pending, approved, rejected or cancelled
    person: UUID | None = None
    kind: UUID | None = None


@query("leave.request.list", permission=READ, audiences=MANAGE)
def request_list(ctx: Context, data: RequestFilter) -> dict[str, Any]:
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_request_status")
    out = page_of(ctx, lambda after, limit: store().requests.page(
        ctx.container.id, after, limit, statuses=[data.status] if data.status else [], person=data.person,
        kind=data.kind), data, lambda r: r)
    return {**out, "items": shapes.requests(out["items"])}


@query("leave.request.show", permission=READ, audiences=MANAGE)
def request_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.requests([requests.request(ctx, data.id)])[0]


@dataclass
class Ask:
    kind: UUID
    start_on: date
    end_on: date | None = None  # the same day unless said
    start_half: bool = False  # starts at midday
    end_half: bool = False  # ends at midday
    reason: str = ""


@dataclass(kw_only=True)
class AskFor(Ask):
    person: UUID
    approve: bool = False  # approve it at once, as for leave already taken
    note: str = ""


@command("leave.request.create", permission=WRITE, audiences=MANAGE)
def request_create(ctx: Context, data: AskFor) -> dict[str, Any]:
    """Ask for leave for a member, without the notice the kind needs; approved at once where said."""
    with refusals():
        return shapes.requests([requests.ask(ctx, data.person, _given(data, ("person",)), by_staff=True)])[0]


@dataclass
class Decide:
    id: UUID
    answer: str  # approve or reject
    note: str = ""  # needed to reject


@command("leave.request.decide", permission=WRITE, audiences=MANAGE)
def request_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.requests([requests.decide(ctx, data.id, data.answer, data.note, as_staff=True)])[0]


@command("leave.request.cancel", permission=WRITE, audiences=MANAGE)
def request_cancel(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.requests([requests.cancel(ctx, data.id, as_staff=True)])[0]


@dataclass
class Between:
    start: date | None = None  # today unless said
    end: date | None = None  # four weeks on unless said


@query("leave.calendar.show", permission=READ, audiences=MANAGE)
def calendar_show(ctx: Context, data: Between) -> dict[str, Any]:
    """Approved leave between two days, and the holidays."""
    start = data.start or today()
    end = data.end or start + timedelta(days=28)
    with refusals():
        if end < start or (end - start).days > 400:
            raise Rejected("end", "invalid_range")
    return {"start": start, "end": end,
            "leave": shapes.requests(store().requests.away(ctx.container.id, start, end)),
            "holidays": [shapes.holiday(h) for h in store().holidays.between(ctx.container.id, start, end)]}


OPERATIONS = [kind_list, kind_create, kind_update, holiday_list, holiday_add, holiday_remove, balance_list,
              balance_set, year_close, request_list, request_show, request_create, request_decide, request_cancel,
              calendar_show]
