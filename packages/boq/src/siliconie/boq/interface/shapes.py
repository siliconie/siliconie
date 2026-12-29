"""How boq's records are shown. Money and quantities are decimal strings."""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any
from uuid import UUID

from ..domain import entities as e
from ..domain import rules


def plain(value: Decimal | None) -> str | None:
    """A quantity without trailing zeros: 12.5, not 12.5000."""
    if value is None:
        return None
    out = f"{value:f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


def money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def bill(b: e.Bill) -> dict[str, Any]:
    return {"id": b.id, "place": b.container_id, "title": b.title, "reference": b.reference, "currency": b.currency,
            "notes": b.notes, "subject_type": b.subject_type or None, "subject_id": b.subject_id or None,
            "status": b.status, "versions": b.versions, "show_workings": b.show_workings,
            "created_at": b.created_at, "updated_at": b.updated_at}


def line(x: e.Line, *, blank: bool = False, workings: bool = True,
         section_total: Decimal | None = None) -> dict[str, Any]:
    out = {"id": x.id, "kind": x.kind, "number": x.number, "code": x.code, "section": x.parent_id, "title": x.title,
           "description": x.description}
    if not blank:
        out["origin"] = x.origin
    if x.kind == e.SECTION:
        return out if blank else {**out, "total": money(section_total)}
    rate = x.rate if x.provisional or not blank else None
    amount = rules.amount(x.quantity, rate) if x.quantity is not None and rate is not None else None
    if workings:
        out["workings"] = x.workings
    return {**out, "unit": x.unit, "quantity": plain(x.quantity), "rate_only": x.quantity == 0,
            "rate": money(rate), "provisional": x.provisional, "specs": x.specs, "amount": money(amount)}


def lines(rows: list[e.Line], *, blank: bool = False, workings: bool = True) -> list[dict[str, Any]]:
    totals = {} if blank else rules.section_totals(rows)
    return [line(x, blank=blank, workings=workings, section_total=totals.get(x.id)) for x in rows]


def full_bill(b: e.Bill, rows: list[e.Line]) -> dict[str, Any]:
    unpriced = sum(1 for x in rows if x.kind == e.ITEM and (x.rate is None or x.quantity is None))
    return {**bill(b), "lines": lines(rows), "total": money(rules.total(rows)), "unpriced": unpriced}


def one_line(rows: list[e.Line], line_id: UUID) -> dict[str, Any]:
    """A line as it now stands in its bill, and what the bill comes to."""
    found = next(x for x in rows if x.id == line_id)
    return {"line": line(found, section_total=rules.section_totals(rows).get(line_id)), **total(rows)}


def total(rows: list[e.Line]) -> dict[str, Any]:
    return {"total": money(rules.total(rows))}


def version(v: e.Version, *, blank: bool = False, shared: bool = False, with_lines: bool = True) -> dict[str, Any]:
    """``blank`` is for people who are to price it: no rates and no total, but the provisional sums. They, and others
    it is ``shared`` with, see the workings only if the bill says so."""
    out = {"id": v.id, "bill": v.bill_id, "number": v.number, "currency": v.currency, "note": v.note,
           "show_workings": v.show_workings, "items": sum(1 for x in v.lines if x.kind == e.ITEM),
           "created_at": v.created_at}
    if not blank:
        out["total"] = money(v.total)
    if with_lines:
        out["lines"] = lines(v.lines, blank=blank, workings=v.show_workings or not (blank or shared))
    return out


def change(c: dict[str, Any]) -> dict[str, Any]:
    out = {"change": c["change"], "line": line(c["line"]), "fields": c["fields"]}
    if "was" in c:
        out["was"] = line(c["was"])
    return out


def offer_line(x: e.OfferLine) -> dict[str, Any]:
    return {"line": x.line, "quantity": plain(x.quantity), "rate": money(x.rate),
            "amount": money(rules.amount(x.quantity, x.rate)), "specs": x.specs, "note": x.note,
            "lead_days": x.lead_days}


def offer(o: e.Offer) -> dict[str, Any]:
    return {"id": o.id, "version": o.version_id, "subject_type": o.subject_type, "subject_id": o.subject_id,
            "status": o.status, "total": money(o.total), "complete": o.complete, "revision": o.revision,
            "revises": o.revises, "note": o.note, "lines": [offer_line(x) for x in o.lines],
            "created_at": o.created_at, "submitted_at": o.submitted_at}


def comparison(v: e.Version, found: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for r in found["offers"]:
        o = r["offer"]
        rows.append({"offer": o.id, "subject_id": o.subject_id, "total": money(o.total), "complete": o.complete,
                     "missing": r["missing"], "specs_failed": r["specs_failed"], "lowest_total": r["lowest_total"],
                     "cells": [{**c, "offered": offer_line(c["offered"]) if c["offered"] else None}
                               for c in r["cells"]]})
    return {"version": v.id, "currency": v.currency, "lowest_total": money(found["lowest_total"]),
            "lines": lines(v.lines), "offers": rows}


def measurement(x: e.Measurement) -> dict[str, Any]:
    return {"id": x.id, "bill": x.bill_id, "version": x.version_id, "offer": x.offer_id, "number": x.number,
            "status": x.status, "value": money(x.value), "previous": money(x.previous),
            "this_time": money(x.value - x.previous), "measured_on": x.measured_on, "note": x.note,
            "created_at": x.created_at, "finished_at": x.finished_at}


def full_measurement(x: e.Measurement, v: e.Version, rates: Mapping[UUID, Decimal]) -> dict[str, Any]:
    """Every item with what the bill has, what is done to date and what that is worth."""
    rows = []
    for item in v.lines:
        if item.kind != e.ITEM:
            continue
        done, at = x.quantities.get(item.id, e.ZERO), rates.get(item.id)
        rows.append({"line": item.id, "number": item.number, "title": item.title, "unit": item.unit,
                     "quantity": plain(item.quantity), "done": plain(done), "rate": money(at),
                     "amount": money(rules.amount(done, at)) if at is not None else None})
    return {**measurement(x), "currency": v.currency, "over": rules.over(v, x.quantities), "lines": rows}
