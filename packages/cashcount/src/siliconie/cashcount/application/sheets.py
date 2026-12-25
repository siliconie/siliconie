"""Count sheets: drafted by a counter, submitted, signed off by enough other people, then posted line by line."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Returned, SignedOff, Submitted, Voided
from .ports import as_uuid, destination, now, store, today


def sheet(ctx: Context, key: Any, *, lock: bool = False) -> e.Sheet:
    k = as_uuid(key, "sheet") or UUID(int=0)
    s = store().sheets.locked(k) if lock else store().sheets.get(k)
    if s is None or s.container_id != ctx.container.id:
        raise Refused("no_such_count_sheet")
    return s


def total(s: e.Sheet) -> Decimal:
    return sum((x.amount for x in store().lines.of(s.id)), Decimal("0.00"))


def _lines(ctx: Context, sheet_id: UUID, raw: Any) -> list[e.Line]:
    if not isinstance(raw, list) or len(raw) > e.MOST_LINES:
        raise Rejected("lines", "too_many_count_lines")
    out = []
    for i, x in enumerate(raw):
        if not isinstance(x, dict):
            raise Rejected("lines", "invalid")
        method = x.get("method") or "cash"
        if method not in e.METHODS:
            raise Rejected("lines", "invalid_count_method")
        notes = rules.denominations(x.get("denominations"))
        amount = rules.money(x["amount"]) if x.get("amount") not in (None, "") else rules.counted(notes)
        if notes and rules.counted(notes) != amount:
            raise Rejected("lines", "notes_do_not_add_up")
        target, target_id = str(x.get("target") or ""), str(x.get("target_id") or "")
        if target:
            d = destination(target)
            if d is None:
                raise Rejected("lines", "no_such_destination")
            if target_id not in {str(o["id"]) for o in d.options(ctx)}:
                raise Rejected("lines", "no_such_destination")
        label = rules.text(x.get("label"), "lines", 120)
        if not label and target:
            label = next((o["name"] for o in destination(target).options(ctx) if str(o["id"]) == target_id), "")
        out.append(e.Line(id=new_id(), sheet_id=sheet_id, label=label or method, amount=amount, method=method,
                          target=target, target_id=target_id, denominations=notes,
                          note=rules.text(x.get("note"), "lines", 300), position=i))
    return out


def make(ctx: Context, given: dict[str, Any]) -> e.Sheet:
    counted_on = given.get("counted_on") or today(ctx)
    s = e.Sheet(id=new_id(), container_id=ctx.container.id, number="",
                title=rules.text(given.get("title"), "title", 120, needed=True), counted_on=counted_on,
                currency=str(ctx.settings("cashcount.currency") or "TZS"),
                required_signoffs=int(ctx.settings("cashcount.signoffs") or 2),
                note=rules.text(given.get("note"), "note", 1000), prepared_by=ctx.actor.id, created_at=now())
    if s.counted_on > today(ctx):
        raise Rejected("counted_on", "counted_in_the_future")
    s.number = rules.number(store().sheets.next_number(s.container_id, s.counted_on.year), s.counted_on.year)
    store().sheets.add(s)
    store().lines.replace(s.id, _lines(ctx, s.id, given.get("lines") or []))
    ctx.changed("cashcount.sheet", resource=s.id)
    return s


def _mine_to_change(ctx: Context, key: Any) -> e.Sheet:
    s = sheet(ctx, key, lock=True)
    if s.status != e.DRAFT:
        raise Refused("count_sheet_not_a_draft")
    if s.prepared_by != ctx.actor.id:
        raise Refused("not_your_count_sheet")
    return s


def change(ctx: Context, key: Any, given: dict[str, Any]) -> e.Sheet:
    s = _mine_to_change(ctx, key)
    if "title" in given:
        s.title = rules.text(given["title"], "title", 120, needed=True)
    if "note" in given:
        s.note = rules.text(given["note"], "note", 1000)
    if "lines" in given:
        store().lines.replace(s.id, _lines(ctx, s.id, given["lines"] or []))
    store().sheets.save(s)
    ctx.changed("cashcount.sheet", resource=s.id)
    return s


def submit(ctx: Context, key: Any) -> e.Sheet:
    s = _mine_to_change(ctx, key)
    if total(s) <= 0:
        raise Refused("count_sheet_is_empty")
    s.status, s.submitted_at, s.returned_reason = e.SUBMITTED, now(), ""
    store().sheets.save(s)
    ctx.emit(Submitted(sheet=s.id, container=s.container_id, number=s.number, total=str(total(s))))
    ctx.changed("cashcount.sheet", resource=s.id)
    return s


def shape(s: e.Sheet) -> dict[str, Any]:
    lines = store().lines.of(s.id)
    return {"id": s.id, "number": s.number, "title": s.title, "counted_on": s.counted_on, "currency": s.currency,
            "status": s.status, "note": s.note, "prepared_by": s.prepared_by, "submitted_at": s.submitted_at,
            "signed_off_at": s.signed_off_at, "returned_reason": s.returned_reason, "void_reason": s.void_reason,
            "required_signoffs": s.required_signoffs, "total": sum((x.amount for x in lines), Decimal("0.00")),
            "lines": [{"id": x.id, "label": x.label, "amount": x.amount, "method": x.method, "target": x.target,
                       "target_id": x.target_id, "denominations": x.denominations, "note": x.note} for x in lines],
            "signoffs": [{"person": g.person_id, "signed_at": g.signed_at, "note": g.note}
                         for g in store().signoffs.of(s.id)]}


def sign(ctx: Context, key: Any, note: str = "") -> e.Sheet:
    """Sign a submitted sheet off. The counter can't, nor can anyone twice; the last one needed posts it."""
    s = sheet(ctx, key, lock=True)
    if s.status != e.SUBMITTED:
        raise Refused("count_sheet_not_submitted")
    if s.prepared_by == ctx.actor.id:
        raise Refused("counter_cannot_sign")
    done = store().signoffs.of(s.id)
    if any(g.person_id == ctx.actor.id for g in done):
        raise Refused("signed_already")
    store().signoffs.add(e.Signoff(id=new_id(), sheet_id=s.id, person_id=ctx.actor.id, signed_at=now(),
                                   note=rules.text(note, "note", 300)))
    if len(done) + 1 >= s.required_signoffs:
        s.status, s.signed_off_at = e.SIGNED_OFF, now()
        store().sheets.save(s)
        found = shape(s)
        for target in sorted({x.target for x in store().lines.of(s.id) if x.target}):
            destination(target).post(ctx, found, [x for x in found["lines"] if x["target"] == target])
        ctx.emit(SignedOff(sheet=s.id, container=s.container_id, number=s.number, total=str(found["total"]),
                           currency=s.currency))
    ctx.changed("cashcount.sheet", resource=s.id)
    return s


def send_back(ctx: Context, key: Any, reason: str) -> e.Sheet:
    """Anyone who may sign sends a submitted sheet back to its counter, with a reason; its sign-offs go."""
    s = sheet(ctx, key, lock=True)
    if s.status != e.SUBMITTED:
        raise Refused("count_sheet_not_submitted")
    s.status, s.returned_reason = e.DRAFT, rules.text(reason, "reason", 300, needed=True)
    store().signoffs.clear(s.id)
    store().sheets.save(s)
    ctx.emit(Returned(sheet=s.id, container=s.container_id, number=s.number, counter=s.prepared_by,
                      reason=s.returned_reason))
    ctx.changed("cashcount.sheet", resource=s.id)
    return s


def void(ctx: Context, key: Any, reason: str) -> e.Sheet:
    """Call a sheet off. A signed-off one takes back what it posted."""
    s = sheet(ctx, key, lock=True)
    if s.status == e.VOIDED:
        raise Refused("count_sheet_voided")
    posted = s.status == e.SIGNED_OFF
    s.status, s.void_reason, s.voided_by = e.VOIDED, rules.text(reason, "reason", 300, needed=True), ctx.actor.id
    store().sheets.save(s)
    if posted:
        found = shape(s)
        for target in sorted({x.target for x in store().lines.of(s.id) if x.target}):
            d = destination(target)
            if d is not None:
                d.unpost(ctx, found)
    ctx.emit(Voided(sheet=s.id, container=s.container_id, number=s.number, reason=s.void_reason))
    ctx.changed("cashcount.sheet", resource=s.id)
    return s
