"""Boq's rules, free of storage."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

CENT, FINE = Decimal("0.01"), Decimal("0.0001")
MOST_QUANTITY, MOST_RATE = Decimal("1000000000"), Decimal("1000000000000")
_KEY = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")


# -- values ---------------------------------------------------------------------------------------------------------
def number(value: Any) -> Decimal | None:
    """A finite number, or None for anything else."""
    if value is None or isinstance(value, bool):
        return None
    try:
        found = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    return found if found.is_finite() else None


def quantity(value: Any, field: str = "quantity", *, zero: bool = False) -> Decimal:
    """At most 4 decimal places; above 0, or from 0 for work measured and for items that are "rate only"."""
    found = number(value)
    if found is None or found > MOST_QUANTITY or found < 0 or (found == 0 and not zero):
        raise Rejected(field, "invalid_boq_quantity")
    kept = found.quantize(FINE, rounding=ROUND_HALF_UP)
    if kept != found:
        raise Rejected(field, "invalid_boq_quantity")
    return kept


def rate(value: Any, field: str = "rate") -> Decimal:
    """Money for one unit, in hundredths; 0 when it is priced within another line."""
    found = number(value)
    if found is None or not 0 <= found <= MOST_RATE:
        raise Rejected(field, "invalid_boq_rate")
    kept = found.quantize(CENT, rounding=ROUND_HALF_UP)
    if kept != found:
        raise Rejected(field, "invalid_boq_rate")
    return kept


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", found):
        raise Rejected("currency", "invalid_boq_currency")
    return found


def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    found = str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def amount(qty: Decimal, unit_rate: Decimal) -> Decimal:
    return (qty * unit_rate).quantize(CENT, rounding=ROUND_HALF_UP)


# -- specs ----------------------------------------------------------------------------------------------------------
def specs(value: Any) -> list[dict[str, Any]]:
    """What an item must be: ``{"key", "label", "op", "value", "max", "required"}`` each."""
    if not isinstance(value, list):
        raise Rejected("specs", "invalid_boq_spec")
    if len(value) > e.MAX_SPECS:
        raise Rejected("specs", "too_many")
    out: list[dict[str, Any]] = []
    for given in value:
        if not isinstance(given, Mapping):
            raise Rejected("specs", "invalid_boq_spec")
        key = str(given.get("key") or "").strip().lower()
        op = given.get("op") or e.TEXT
        low, high = number(given.get("value")), number(given.get("max"))
        wanted = str(given.get("value") if given.get("value") is not None else "").strip()[:300]
        if (not _KEY.match(key) or op not in e.SPEC_OPS or any(s["key"] == key for s in out)
                or (op in (e.GTE, e.LTE, e.BETWEEN) and low is None)
                or (op == e.BETWEEN and (high is None or high < low))
                or (op == e.EQ and not wanted)):
            raise Rejected("specs", "invalid_boq_spec")
        spec = {"key": key, "label": str(given.get("label") or key).strip()[:120], "op": op, "value": wanted,
                "required": bool(given.get("required", True))}
        if op == e.BETWEEN:
            spec["max"] = str(high)
        out.append(spec)
    return out


def check_specs(wanted: Iterable[Mapping[str, Any]], offered: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each spec with what was offered and whether it meets it: None where it is only read, or is optional and was
    left out. This compares what both sides said; it proves nothing about the goods."""
    out = []
    for spec in wanted:
        said = offered.get(spec["key"])
        given = said is not None and str(said).strip() != ""
        ok: bool | None
        if spec["op"] == e.TEXT:
            ok = None
        elif not given:
            ok = False if spec["required"] else None
        else:
            n, low = number(said), number(spec["value"])
            if spec["op"] == e.EQ:
                ok = n == low if n is not None and low is not None else \
                    str(said).strip().lower() == spec["value"].lower()
            elif n is None:
                ok = False
            elif spec["op"] == e.GTE:
                ok = n >= low
            elif spec["op"] == e.LTE:
                ok = n <= low
            else:
                ok = low <= n <= Decimal(spec["max"])
        out.append({"key": spec["key"], "label": spec["label"], "offered": said if given else None, "ok": ok})
    return out


def workings(value: Any) -> list[dict[str, Any]]:
    """How a quantity came about, a row for each part: ``{"values": {"Length": "12", "Number": "2"}, "total": "24"}``.
    Kept to be read; nothing is worked out from it."""
    if not isinstance(value, list):
        raise Rejected("workings", "invalid_boq_workings")
    if len(value) > e.MAX_WORKINGS:
        raise Rejected("workings", "too_many")
    out: list[dict[str, Any]] = []
    for row in value:
        said = row.get("values") if isinstance(row, Mapping) else None
        total = number(row.get("total")) if isinstance(row, Mapping) else None
        if (not isinstance(said, Mapping) or len(said) > e.MAX_VALUES or total is None or abs(total) > MOST_QUANTITY
                or any(isinstance(v, (Mapping, list)) for v in said.values())):
            raise Rejected("workings", "invalid_boq_workings")
        out.append({"values": {str(k).strip()[:80]: str(v if v is not None else "").strip()[:80]
                               for k, v in said.items()},
                    "total": f"{total.quantize(FINE, rounding=ROUND_HALF_UP):f}"})
    return out


# -- the tree -------------------------------------------------------------------------------------------------------
def ordered(lines: Iterable[e.Line]) -> list[e.Line]:
    """Every line in reading order, numbered 1, 1.1, 1.1.1..."""
    inside: dict[UUID | None, list[e.Line]] = {}
    for line in lines:
        inside.setdefault(line.parent_id, []).append(line)
    out: list[e.Line] = []

    def walk(parent: UUID | None, before: str) -> None:
        for n, line in enumerate(sorted(inside.get(parent, []), key=lambda x: (x.position, str(x.id))), start=1):
            line.number = f"{before}{n}"
            out.append(line)
            walk(line.id, f"{line.number}.")

    walk(None, "")
    return out


def under(lines: Iterable[e.Line], line_id: UUID) -> set[UUID]:
    """The line and everything inside it."""
    found = {line_id}
    rows = list(lines)
    while True:
        more = {x.id for x in rows if x.parent_id in found} - found
        if not more:
            return found
        found |= more


def place(lines: list[e.Line], line: e.Line, parent_id: UUID | None, after: UUID | None, *,
          first: bool) -> list[e.Line]:
    """Put ``line`` in a section: after one of its lines, first, or last. Answers every line whose place changed."""
    by_id = {x.id: x for x in lines}
    if parent_id is not None:
        parent = by_id.get(parent_id)
        if parent is None or parent.kind != e.SECTION or parent_id in under(lines, line.id):
            raise Rejected("section", "invalid_boq_section")
    line.parent_id = parent_id
    beside = sorted((x for x in lines if x.parent_id == parent_id and x.id != line.id),
                    key=lambda x: (x.position, str(x.id)))
    at = len(beside)
    if first:
        at = 0
    elif after is not None:
        found = [i for i, x in enumerate(beside) if x.id == after]
        if not found:
            raise Rejected("after", "invalid_boq_section")
        at = found[0] + 1
    beside.insert(at, line)
    changed = [line]
    for i, x in enumerate(beside):
        if x.position != i:
            x.position = i
            if x is not line:
                changed.append(x)
    everything = lines if any(x.id == line.id for x in lines) else [*lines, line]
    if any(x.number.count(".") >= e.MAX_DEPTH and x.kind == e.SECTION for x in ordered(everything)):
        raise Rejected("section", "boq_too_deep")
    return changed


def holds_together(line: e.Line) -> None:
    """An item's values hang together; a section has none of them."""
    if line.kind == e.SECTION:
        if line.unit or line.quantity is not None or line.rate is not None or line.provisional or line.specs\
                or line.workings:
            raise Rejected("kind", "boq_section_has_no_price")


def total(lines: Iterable[e.Line]) -> Decimal | None:
    """What the items come to, or None while one has no rate."""
    out = Decimal("0.00")
    for line in lines:
        if line.kind != e.ITEM:
            continue
        if line.rate is None or line.quantity is None:
            return None
        out += amount(line.quantity, line.rate)
    return out


def section_totals(lines: Iterable[e.Line]) -> dict[UUID, Decimal]:
    """What each section's items come to so far, the unpriced ones aside."""
    rows = list(lines)
    by_id = {x.id: x for x in rows}
    out = {x.id: Decimal("0.00") for x in rows if x.kind == e.SECTION}
    for line in rows:
        if line.kind == e.ITEM and line.rate is not None and line.quantity is not None:
            up = line.parent_id
            while up is not None:
                out[up] += amount(line.quantity, line.rate)
                up = by_id[up].parent_id
    return out


def may_freeze(lines: list[e.Line]) -> None:
    items = [x for x in lines if x.kind == e.ITEM]
    if not items:
        raise Refused("boq_empty")
    unready = [x.number for x in items
               if not x.unit or x.quantity is None or (x.provisional and x.rate is None)]
    if unready:
        raise Refused("boq_lines_unfinished", unready)


def changes(old: e.Version, new: e.Version) -> list[dict[str, Any]]:
    """What is different from one version to another, in the new one's order, then what was taken out."""
    looked = ("code", "title", "description", "unit", "quantity", "rate", "provisional", "specs")
    before, now = {x.id: x for x in old.lines}, {x.id: x for x in new.lines}
    out: list[dict[str, Any]] = []
    for line in new.lines:
        was = before.get(line.id)
        if was is None:
            out.append({"change": "added", "line": line, "fields": []})
        elif fields := [f for f in looked if getattr(was, f) != getattr(line, f)]:
            out.append({"change": "changed", "line": line, "was": was, "fields": fields})
    return out + [{"change": "removed", "line": x, "fields": []} for x in old.lines if x.id not in now]


# -- offers ---------------------------------------------------------------------------------------------------------
def items_of(version: e.Version) -> dict[UUID, e.Line]:
    return {x.id: x for x in version.lines if x.kind == e.ITEM}


def offer_lines(version: e.Version, given: Any) -> list[e.OfferLine]:
    """Rates for a version's items, in its order. Provisional items are carried as the owner set them."""
    if not isinstance(given, list):
        raise Rejected("lines", "invalid_boq_offer")
    items = items_of(version)
    said: dict[UUID, e.OfferLine] = {}
    for row in given:
        if not isinstance(row, Mapping):
            raise Rejected("lines", "invalid_boq_offer")
        try:
            line = items.get(UUID(str(row.get("line"))))
        except ValueError:
            line = None
        if line is None or line.id in said or line.provisional:
            raise Rejected("lines", "invalid_boq_offer")
        assert line.quantity is not None
        qty = line.quantity
        if row.get("quantity") not in (None, ""):
            qty = quantity(row["quantity"], "lines", zero=line.quantity == 0)
        if qty > line.quantity:
            raise Rejected("lines", "boq_offer_over_quantity")
        offered = row.get("specs") or {}
        days = row.get("lead_days")
        if not isinstance(offered, Mapping) or len(offered) > e.MAX_SPECS or (
                days is not None and (isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 3650)):
            raise Rejected("lines", "invalid_boq_offer")
        said[line.id] = e.OfferLine(line=line.id, quantity=qty, rate=rate(row.get("rate"), "lines"),
                                    specs={str(k)[:40]: str(v)[:300] for k, v in offered.items() if v is not None},
                                    note=text(row.get("note"), "lines", 1000), lead_days=days)
    out = []
    for line in version.lines:
        if line.id in said:
            out.append(said[line.id])
        elif line.kind == e.ITEM and line.provisional:
            out.append(e.OfferLine(line=line.id, quantity=line.quantity, rate=line.rate))
    return out


def revised_lines(version: e.Version, old: list[e.OfferLine], given: Any) -> list[e.OfferLine]:
    """The old lines with new rates for those given; what a new row does not say stays as it was offered."""
    merged = {x.line: x for x in old}
    owner_s = {x.id for x in version.lines if x.provisional}
    asked = items_of(version)
    new = [x for x in offer_lines(version, given) if x.line not in owner_s]
    said = {UUID(str(row["line"])): row for row in given}
    for x in new:
        was, row = merged.get(x.line), said[x.line]
        if was is not None:
            if asked[x.line].quantity == 0 and x.rate > was.rate:  # the total would not show it
                raise Rejected("lines", "boq_rate_only_higher")
            if row.get("quantity") in (None, ""):
                x.quantity = was.quantity
            for field in ("specs", "note", "lead_days"):
                if field not in row:
                    setattr(x, field, getattr(was, field))
        merged[x.line] = x
    return [merged[x.id] for x in version.lines if x.id in merged]


def prices_something(version: e.Version, lines: Iterable[e.OfferLine]) -> bool:
    """Whether there is a rate of the offer's own, not only the owner's provisional sums."""
    items = items_of(version)
    return any(not items[x.line].provisional for x in lines)


def offered_total(lines: Iterable[e.OfferLine]) -> Decimal:
    return sum((amount(x.quantity, x.rate) for x in lines), Decimal("0.00"))


def missing(version: e.Version, lines: Iterable[e.OfferLine]) -> list[str]:
    """The numbers of items an offer leaves out, or offers less of than was asked."""
    said = {x.line: x.quantity for x in lines}
    return [x.number for x in version.lines if x.kind == e.ITEM and (x.id not in said or said[x.id] < x.quantity)]


def compare(version: e.Version, offers: list[e.Offer]) -> dict[str, Any]:
    """Offers side by side. Only complete offers can have the lowest total; a line's lowest rate is among those
    offering it."""
    lowest: dict[UUID, Decimal] = {}
    said = {o.id: {x.line: x for x in o.lines} for o in offers}
    for rows in said.values():
        for x in rows.values():
            lowest[x.line] = min(lowest.get(x.line, x.rate), x.rate)
    best = min((o.total for o in offers if o.complete), default=None)
    out = []
    for o in sorted(offers, key=lambda x: (not x.complete, x.total, str(x.id))):
        cells, failed = [], 0
        for line in version.lines:
            if line.kind != e.ITEM:
                continue
            x = said[o.id].get(line.id)
            checks = check_specs(line.specs, x.specs) if x else []
            failed += sum(1 for c in checks if c["ok"] is False)
            cells.append({"line": line.id, "offered": x, "full_quantity": bool(x and x.quantity >= line.quantity),
                          "specs": checks, "lowest": bool(x and not line.provisional and x.rate == lowest[line.id])})
        out.append({"offer": o, "cells": cells, "missing": missing(version, o.lines), "specs_failed": failed,
                    "lowest_total": o.complete and o.total == best})
    return {"lowest_total": best, "offers": out}


# -- measurements ---------------------------------------------------------------------------------------------------
def measured(version: e.Version, given: Any) -> dict[UUID, Decimal]:
    """How much is done to date, by line; 0 for a line not begun."""
    if not isinstance(given, Mapping):
        raise Rejected("quantities", "invalid_boq_measurement")
    items = items_of(version)
    out: dict[UUID, Decimal] = {}
    for key, value in given.items():
        try:
            line = items[UUID(str(key))]
        except (ValueError, KeyError):
            raise Rejected("quantities", "invalid_boq_measurement") from None
        out[line.id] = quantity(value, "quantities", zero=True)
    return out


def over(version: e.Version, quantities: Mapping[UUID, Decimal]) -> list[str]:
    """The numbers of lines measured beyond what the bill has."""
    return [x.number for x in version.lines
            if x.kind == e.ITEM and quantities.get(x.id, e.ZERO) > (x.quantity or e.ZERO)]


def rates(version: e.Version, offer: e.Offer | None, offered_on: e.Version | None) -> dict[UUID, Decimal]:
    """What a unit of each line is worth: the offer's rate; the bill's for lines added after the offer was made. A
    line the offer left out has none: the owner's estimate is not a price anyone agreed."""
    if offer is None or offered_on is None:
        return {k: x.rate for k, x in items_of(version).items() if x.rate is not None}
    said, asked = {x.line: x.rate for x in offer.lines}, items_of(offered_on)
    return {**{k: x.rate for k, x in items_of(version).items() if x.rate is not None and k not in asked}, **said}


def value(version: e.Version, quantities: Mapping[UUID, Decimal], at: Mapping[UUID, Decimal]) -> Decimal:
    unpriced = [x.number for x in version.lines if x.id in quantities and x.id not in at]
    if unpriced:
        raise Refused("boq_no_rate", unpriced)
    return sum((amount(q, at[k]) for k, q in quantities.items()), Decimal("0.00"))


def still_there(version: e.Version, quantities: Mapping[UUID, Decimal]) -> None:
    """Work already measured cannot vanish: a later version keeps those lines, at a lower quantity if need be."""
    if set(quantities) - set(items_of(version)):
        raise Refused("boq_measured_line_removed")
