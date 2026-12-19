"""Scoring's rules, free of storage: what a sheet may say, what scores are allowed, and the sums."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from fractions import Fraction
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

_KEY = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")
CENT, HUNDRED = Decimal("0.01"), Decimal("100")
MOST_VALUE, MOST_POINTS = Decimal("1e20"), Decimal("1000")


def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    found = str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def number(value: Any, field: str, code: str, *, most: Decimal, places: int = 2, zero: bool = True) -> Decimal:
    """A number from 0 (or above it) to ``most``, with at most ``places`` decimals."""
    try:
        found = None if value is None or isinstance(value, bool) else Decimal(str(value).strip())
    except InvalidOperation:
        found = None
    if found is None or not found.is_finite() or not 0 <= found <= most or (found == 0 and not zero) \
            or found != round(found, places):
        raise Rejected(field, code)
    return round(found, places)


# -- sheets ---------------------------------------------------------------------------------------------------------
def criteria(value: Any) -> list[e.Criterion]:
    """``{"key", "title", "weight", "kind", "guide", "max", "pass_mark"}`` each; a key is made where none is given."""
    if not isinstance(value, list):
        raise Rejected("criteria", "invalid_scoring_criterion")
    if len(value) > e.MAX_CRITERIA:
        raise Rejected("criteria", "too_many")
    out: list[e.Criterion] = []
    for n, given in enumerate(value, start=1):
        at = f"criteria.{n}"
        if not isinstance(given, Mapping) or set(given) - {"key", "title", "weight", "kind", "guide", "max",
                                                           "pass_mark"}:
            raise Rejected(at, "invalid_scoring_criterion")
        key, kind = str(given.get("key") or f"c{n}"), given.get("kind") or e.SCORED
        if not _KEY.match(key) or any(c.key == key for c in out):
            raise Rejected(f"{at}.key", "invalid_scoring_key")
        if kind not in e.KINDS:
            raise Rejected(f"{at}.kind", "invalid_scoring_kind")
        if kind != e.SCORED and (given.get("max") is not None or given.get("pass_mark") not in (None, "")):
            raise Rejected(at, "scoring_measured_has_no_points")
        most = number(given.get("max", 10), f"{at}.max", "invalid_scoring_points", most=MOST_POINTS, zero=False)
        least = given.get("pass_mark")
        out.append(e.Criterion(
            key=key, title=text(given.get("title"), f"{at}.title", 200, required=True), kind=kind,
            guide=text(given.get("guide"), f"{at}.guide", 2000), max=most,
            weight=number(given.get("weight"), f"{at}.weight", "invalid_scoring_weight", most=HUNDRED, zero=False),
            pass_mark=None if least in (None, "") else number(least, f"{at}.pass_mark", "invalid_scoring_points",
                                                              most=most)))
    return out


def values(sheet: e.Sheet, given: Any) -> dict[str, Decimal]:
    """An entry's measured values: above 0, and only for measured criteria."""
    keys = {c.key for c in sheet.measured}
    if not isinstance(given, Mapping) or set(given) - keys:
        raise Rejected("values", "invalid_scoring_value")
    return {k: number(v, f"values.{k}", "invalid_scoring_value", most=MOST_VALUE, places=4, zero=False)
            for k, v in given.items()}


def check_tie_break(sheet: e.Sheet) -> None:
    if sheet.tie_break and sheet.tie_break not in {c.key for c in sheet.criteria}:
        raise Rejected("tie_break", "invalid_scoring_key")


def may_open(sheet: e.Sheet, entries: list[e.Entry], scorers: list[e.Scorer]) -> None:
    if sum((c.weight for c in sheet.criteria), Decimal(0)) != HUNDRED:
        raise Refused("scoring_weights_not_100")
    check_tie_break(sheet)
    if not entries:
        raise Refused("scoring_no_entries")
    if sheet.scored and sum(1 for s in scorers if s.counts) < sheet.needed:
        raise Refused("scoring_too_few_scorers")


# -- scores ---------------------------------------------------------------------------------------------------------
def marks(sheet: e.Sheet, entries: list[e.Entry], before: Mapping[UUID, Mapping[str, e.Mark]], given: Any
          ) -> dict[UUID, dict[str, e.Mark]]:
    """One person's scores with the new ones put in: ``{entry: {criterion: {"points", "comment"}}}``. None takes one
    out."""
    if not isinstance(given, Mapping):
        raise Rejected("marks", "invalid_scoring_mark")
    most = {c.key: c.max for c in sheet.scored}
    known = {str(x.id): x.id for x in entries if not x.excluded}
    out = {k: dict(v) for k, v in before.items()}
    for entry, said in given.items():
        if str(entry) not in known or not isinstance(said, Mapping) or set(said) - set(most):
            raise Rejected("marks", "invalid_scoring_mark")
        mine = out.setdefault(known[str(entry)], {})
        for key, mark in said.items():
            at = f"marks.{entry}.{key}"
            if mark is None:
                mine.pop(key, None)
                continue
            if not isinstance(mark, Mapping) or set(mark) - {"points", "comment"}:
                raise Rejected(at, "invalid_scoring_mark")
            mine[key] = e.Mark(points=number(mark.get("points"), at, "invalid_scoring_mark", most=most[key]),
                               comment=text(mark.get("comment"), at, 2000))
    return out


def missing(sheet: e.Sheet, entries: Iterable[e.Entry], scorer: e.Scorer) -> int:
    """How many scores the person still owes."""
    return sum(1 for x in entries if not x.excluded for c in sheet.scored
               if c.key not in scorer.marks.get(x.id, {}))


def may_close(sheet: e.Sheet, entries: list[e.Entry], scorers: list[e.Scorer]) -> None:
    if all(x.excluded for x in entries):
        raise Refused("scoring_no_entries")
    if sheet.scored:
        counted = [s for s in scorers if s.counts]
        if any(s.status != e.SUBMITTED or missing(sheet, entries, s) for s in counted):
            raise Refused("scoring_unfinished")
        if len(counted) < sheet.needed:
            raise Refused("scoring_too_few_scorers")
    if any(c.key not in x.values for x in entries if not x.excluded for c in sheet.measured):
        raise Refused("scoring_values_missing")


# -- the sums -------------------------------------------------------------------------------------------------------
def _round(value: Fraction) -> Decimal:
    """Exactly to 2 places, halves up."""
    return (Decimal(value.numerator) / Decimal(value.denominator)).quantize(CENT, rounding=ROUND_HALF_UP)


def result(sheet: e.Sheet, entries: list[e.Entry], scorers: list[e.Scorer]) -> list[dict[str, Any]]:
    """Every entry that is in, the best first. See spec/plans/scoring.md for the sums."""
    counted = [s for s in scorers if s.status == e.SUBMITTED]
    rows = [_people_s_part(sheet, x, counted) for x in entries if not x.excluded]
    passed = [r for r in rows if r["passed"]]
    for c in sheet.measured:
        known = [Fraction(r["entry"].values[c.key]) for r in passed]
        for r in rows:
            mine = Fraction(r["entry"].values[c.key])
            share = Fraction(0)
            if r["passed"]:
                share = min(known) / mine if c.kind == e.LOWEST else mine / max(known)
            r["parts"][c.key] = {"value": r["entry"].values[c.key], "points": _round(Fraction(c.weight) * share),
                                 "best": r["passed"] and share == 1}
    for r in rows:
        r["total"] = sum((p["points"] for p in r["parts"].values()), Decimal("0.00")) if r["passed"] else None
    return _ranked(sheet, rows)


def _people_s_part(sheet: e.Sheet, entry: e.Entry, scorers: list[e.Scorer]) -> dict[str, Any]:
    parts: dict[str, dict[str, Any]] = {}
    failed: list[str] = []
    earned = Fraction(0)
    for c in sheet.scored:
        given = [s.marks[entry.id][c.key].points for s in scorers]
        average = sum((Fraction(p) for p in given), Fraction(0)) / len(given)
        earned += Fraction(c.weight) * average / Fraction(c.max)
        if c.pass_mark is not None and average < Fraction(c.pass_mark):
            failed.append(c.key)
        parts[c.key] = {"average": _round(average), "spread": max(given) - min(given),
                        "points": _round(Fraction(c.weight) * average / Fraction(c.max))}
    out_of = sum((Fraction(c.weight) for c in sheet.scored), Fraction(0))
    percent = earned * 100 / out_of if out_of else None
    short = sheet.pass_mark is not None and percent is not None and percent < Fraction(sheet.pass_mark)
    return {"entry": entry, "parts": parts, "scored_percent": None if percent is None else _round(percent),
            "passed": not failed and not short, "failed": failed, "below_pass_mark": short}


def _ranked(sheet: e.Sheet, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def worth(r: dict[str, Any]) -> tuple[Decimal, Decimal]:
        return r["total"], r["parts"][sheet.tie_break]["points"] if sheet.tie_break else Decimal(0)

    inside = sorted((r for r in rows if r["passed"]), key=lambda r: (worth(r), -r["entry"].position), reverse=True)
    for r in inside:
        r["rank"] = 1 + sum(1 for other in inside if worth(other) > worth(r))
        r["tied"] = sum(1 for other in inside if worth(other) == worth(r)) > 1
    outside = [{**r, "rank": None, "tied": False} for r in rows if not r["passed"]]
    return inside + outside
