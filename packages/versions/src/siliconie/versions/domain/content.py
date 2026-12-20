"""What items may say: the fields a kind declares, how values are checked and kept, and comparing two texts."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any
from uuid import UUID

from .errors import Rejected

TEXT, NUMBER, YES_NO, DATE, CHOICE, FILE = "text", "number", "yes_no", "date", "choice", "file"
MAX_VALUES = 50  # in a field that takes many
COMPARED = 1_000_000  # lines of one text times lines of the other, above which they are not matched line by line


@dataclass(frozen=True)
class Field:
    """A value items of a type have beside their title and body."""

    key: str
    kind: str = TEXT
    label: Any = ""
    required: bool = False
    many: bool = False  # a list of values
    options: tuple[str, ...] = ()  # of a choice
    most: int = 2000  # characters of a text


@dataclass(frozen=True)
class ItemType:
    """A type of item in a kind's trees. ``under`` names the types it may be put under, "" for the top; None for
    anywhere."""

    key: str
    label: Any = ""
    fields: tuple[Field, ...] = ()
    under: tuple[str, ...] | None = None
    body: bool = True


def text(value: Any, field: str, most: int, *, required: bool = False, lines: bool = False) -> str:
    """Text as it is kept: one line, trimmed, unless ``lines``."""
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise Rejected(field, "text_expected")
    if "\x00" in value or any("\ud800" <= c <= "\udfff" for c in value):  # no database keeps these
        raise Rejected(field, "invalid")
    value = value.replace("\r\n", "\n").replace("\r", "\n") if lines else " ".join(value.split())
    if required and not value.strip():
        raise Rejected(field, "required")
    if len(value) > most:
        raise Rejected(field, "too_long")
    return value


def _one(f: Field, value: Any, at: str) -> Any:
    if f.kind == TEXT:
        return text(value, at, f.most, required=f.many, lines=True)
    if f.kind == YES_NO:
        if not isinstance(value, bool):
            raise Rejected(at, "boolean_expected")
        return value
    if f.kind == NUMBER:
        try:
            found = Decimal(str(value)) if not isinstance(value, bool) else None
        except InvalidOperation:
            found = None
        if found is None or not found.is_finite():
            raise Rejected(at, "number_expected")
        if found and not -12 <= found.adjusted() <= 20 or len(found.as_tuple().digits) > 30:
            raise Rejected(at, "out_of_range")
        kept = format(found, "f")
        kept = kept.rstrip("0").rstrip(".") if "." in kept else kept
        return "0" if kept == "-0" else kept
    if f.kind == DATE:
        try:
            return date.fromisoformat(value).isoformat()
        except (TypeError, ValueError):
            raise Rejected(at, "date_expected") from None
    if f.kind == CHOICE:
        if not isinstance(value, str) or value not in f.options:
            raise Rejected(at, "unknown")
        return value
    if f.kind == FILE:
        try:
            return str(UUID(str(value)))
        except ValueError:
            raise Rejected(at, "uuid_expected") from None
    raise ValueError(f"unknown field kind {f.kind!r}")


def fields(item_type: ItemType, given: dict[str, Any]) -> dict[str, Any]:
    """A type's values as they are kept. Empty ones are left out; a key the type does not have is refused."""
    known = {f.key: f for f in item_type.fields}
    out: dict[str, Any] = {}
    for key in given:
        if key not in known:
            raise Rejected(f"fields.{str(key)[:60]}", "unknown_field")
    for key, f in known.items():
        value, at = given.get(key), f"fields.{key}"
        if value is None or value == "" or value == []:
            if f.required:
                raise Rejected(at, "required")
            continue
        if not f.many:
            out[key] = _one(f, value, at)
            continue
        if not isinstance(value, list):
            raise Rejected(at, "list_expected")
        if len(value) > MAX_VALUES:
            raise Rejected(at, "too_many")
        out[key] = []
        for v in value:
            v = _one(f, v, at)
            if v not in out[key]:
                out[key].append(v)
    return out


def files(item_type: ItemType, values: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for f in item_type.fields:
        if f.kind == FILE and f.key in values:
            found = values[f.key]
            out += [x for x in (found if f.many else [found]) if x not in out]
    return out


def digest(title: str, body: str, values: dict[str, Any]) -> str:
    kept = json.dumps([title, body, values], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(kept.encode()).hexdigest()


# -- comparing two contents -----------------------------------------------------------------------------------------
def lines(old: str, new: str, around: int = 3) -> list[dict[str, Any]]:
    """How one text became another: the parts that differ, with some lines around each. A part is where it starts in
    each text and its lines as ``[mark, line]``, the mark being ``=``, ``-`` or ``+``."""
    a, b = old.split("\n") if old else [], new.split("\n") if new else []
    if a == b:
        return []
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    end = 0
    while end < min(len(a), len(b)) - start and a[-1 - end] == b[-1 - end]:
        end += 1
    mid_a, mid_b = a[start:len(a) - end], b[start:len(b) - end]
    ops = [("equal", 0, start, 0, start)]
    if len(mid_a) * len(mid_b) > COMPARED:
        ops.append(("replace", start, start + len(mid_a), start, start + len(mid_b)))
    else:
        ops += [(op, i + start, j + start, k + start, m + start) for op, i, j, k, m in
                SequenceMatcher(None, mid_a, mid_b).get_opcodes()]
    ops.append(("equal", len(a) - end, len(a), len(b) - end, len(b)))
    out: list[dict[str, Any]] = []
    for n, (op, i, j, k, m) in enumerate(ops):
        if op == "equal":
            if i == j:
                continue
            head, tail = min(around, j - i) if out else 0, min(around, j - i) if n < len(ops) - 1 else 0
            if out and head + tail >= j - i:  # close enough to stay one part
                out[-1]["lines"] += [["=", x] for x in a[i:j]]
                continue
            if out:
                out[-1]["lines"] += [["=", x] for x in a[i:i + head]]
            if tail:
                out.append({"old": j - tail + 1, "new": m - tail + 1, "lines": [["=", x] for x in a[j - tail:j]]})
            continue
        if not out:
            out.append({"old": i + 1, "new": k + 1, "lines": []})
        out[-1]["lines"] += [["-", x] for x in a[i:j]] + [["+", x] for x in b[k:m]]
    return [p for p in out if any(mark != "=" for mark, _ in p["lines"])]

