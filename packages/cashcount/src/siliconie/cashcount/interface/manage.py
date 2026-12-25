"""Cash counts (``manage``): counting onto sheets, submitting, signing off, sending back and voiding."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import sheets
from ..application.ports import destinations, refusals, store

MANAGE = ["manage"]
READ, COUNT, SIGN, VOID = "cashcount.read", "cashcount.count", "cashcount.sign", "cashcount.void"
PERMISSIONS = [READ, COUNT, SIGN, VOID]


@dataclass
class Nothing:
    pass


@query("cashcount.destinations", permission=COUNT, audiences=MANAGE)
def where_to(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Where lines can post here, such as each giving fund."""
    return {"items": [{"key": d.key, "label": str(d.label), "options": d.options(ctx)} for d in destinations()]}


@dataclass
class Listing:
    status: str = ""
    since: date | None = None
    until: date | None = None


@query("cashcount.sheet.list", permission=READ, audiences=MANAGE)
def sheet_list(ctx: Context, data: Listing) -> dict[str, Any]:
    return {"items": [sheets.shape(s) for s in
                      store().sheets.of(ctx.container.id, status=data.status, since=data.since, until=data.until)]}


@dataclass
class One:
    id: UUID


@query("cashcount.sheet.show", permission=READ, audiences=MANAGE)
def sheet_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return sheets.shape(sheets.sheet(ctx, data.id))


@dataclass
class Make:
    title: str
    counted_on: date | None = None
    note: str = ""
    lines: list[dict[str, Any]] | None = None  # [{"label", "amount" or "denominations", "method", "target", ...}]


@command("cashcount.sheet.make", permission=COUNT, audiences=MANAGE)
def sheet_make(ctx: Context, data: Make) -> dict[str, Any]:
    with refusals():
        return sheets.shape(sheets.make(ctx, {"title": data.title, "counted_on": data.counted_on,
                                              "note": data.note, "lines": data.lines or []}))


@dataclass
class Change:
    id: UUID
    title: str | None = None
    note: str | None = None
    lines: list[dict[str, Any]] | None = None


@command("cashcount.sheet.change", permission=COUNT, audiences=MANAGE)
def sheet_change(ctx: Context, data: Change) -> dict[str, Any]:
    """Only the counter changes a draft."""
    with refusals():
        return sheets.shape(sheets.change(ctx, data.id, {k: v for k in ("title", "note", "lines")
                                                         if (v := getattr(data, k)) is not None}))


@command("cashcount.sheet.submit", permission=COUNT, audiences=MANAGE)
def sheet_submit(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return sheets.shape(sheets.submit(ctx, data.id))


@dataclass
class WithNote:
    id: UUID
    note: str = ""


@command("cashcount.sheet.sign", permission=SIGN, audiences=MANAGE)
def sheet_sign(ctx: Context, data: WithNote) -> dict[str, Any]:
    """Sign a submitted sheet off; the last sign-off needed posts each line where it belongs."""
    with refusals():
        return sheets.shape(sheets.sign(ctx, data.id, data.note))


@dataclass
class WithReason:
    id: UUID
    reason: str


@command("cashcount.sheet.send_back", permission=SIGN, audiences=MANAGE)
def sheet_send_back(ctx: Context, data: WithReason) -> dict[str, Any]:
    with refusals():
        return sheets.shape(sheets.send_back(ctx, data.id, data.reason))


@command("cashcount.sheet.void", permission=VOID, audiences=MANAGE)
def sheet_void(ctx: Context, data: WithReason) -> dict[str, Any]:
    """Call a sheet off; a signed-off one takes back what it posted."""
    with refusals():
        return sheets.shape(sheets.void(ctx, data.id, data.reason))


OPERATIONS = [where_to, sheet_list, sheet_show, sheet_make, sheet_change, sheet_submit, sheet_sign, sheet_send_back,
              sheet_void]
