"""Inventory's rules: what names, prices, quantities, options, fields and kind details may be, how a price's total is
worked out, and how stock leaves batches."""
from __future__ import annotations

import re
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence
from uuid import UUID

from . import entities as e
from .errors import Rejected

MAX_INVENTORIES = 20
MAX_CATEGORIES = 500
MAX_DEPTH = 8
MAX_FIELDS = 40
MAX_OPTIONS = 3
MAX_VALUES = 30
MAX_VARIANTS = 200
MAX_PICTURES = 12
MAX_MEDIA = 24
MAX_MATCH = 6
IMAGE, VIDEO = "image", "video"
MAX_TAGS = 15
MAX_COMPONENTS = 50
MAX_ATTRIBUTE_TEXT = 500
MAX_QUANTITY = Decimal("1000000000")
CENT = Decimal("0.01")
STEP = Decimal("0.001")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_KIND = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_KEY = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_NAMESPACE = uuid.UUID("5d0b2b0e-4f4e-4a53-9a6e-0c7f3f1f6a11")  # the old platform's: the same main ids


def main_inventory_id(container_id: UUID) -> UUID:
    """The id of a place's main inventory: always the same for the place."""
    return uuid.uuid5(_NAMESPACE, f"main-inventory:{container_id}")


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split()) if limit <= 300 else str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def _number(value: Any, field: str, code: str) -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, code)
    try:
        found = Decimal(str(value if value not in (None, "") else "x"))
    except InvalidOperation:
        raise Rejected(field, code) from None
    if not found.is_finite():
        raise Rejected(field, code)
    return found


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if not _CURRENCY.match(found):
        raise Rejected("currency", "invalid_currency")
    return found


def money(value: Any, field: str, *, optional: bool = False) -> Decimal | None:
    """Money of 0 or more, to the cent."""
    if optional and value in (None, ""):
        return None
    found = _number(value if value not in (None, "") else 0, field, "invalid_price")
    if found < 0 or found.as_tuple().exponent < -2 or found >= Decimal("1e15"):
        raise Rejected(field, "invalid_price")
    return found.quantize(CENT)


def percent(value: Any, field: str) -> Decimal:
    found = _number(value if value not in (None, "") else 0, field, "invalid_percentage")
    if not (0 <= found <= 100) or found.as_tuple().exponent < -2:
        raise Rejected(field, "invalid_percentage")
    return found


def quantity(value: Any, field: str = "quantity", *, positive: bool = True, allow_zero: bool = False) -> Decimal:
    """A quantity with at most 3 decimals: kilos, litres and metres work, whole items are whole numbers."""
    found = _number(value, field, "invalid_quantity")
    if found.as_tuple().exponent < -3 or abs(found) >= MAX_QUANTITY:
        raise Rejected(field, "invalid_quantity")
    if positive and (found < 0 or (found == 0 and not allow_zero)):
        raise Rejected(field, "invalid_quantity")
    return found.quantize(STEP)


def plain(value: Decimal) -> str:
    """A quantity without trailing zeros: 20, 2.5."""
    return format(value.normalize(), "f")


def total(base: Decimal, discount: Decimal, tax: Decimal, transport: Decimal) -> Decimal:
    """What a buyer pays for one: the base less the discount, then the tax on that, then transport."""
    after = base * (Decimal(100) - discount) / Decimal(100)
    taxed = after * (Decimal(100) + tax) / Decimal(100)
    return (taxed + transport).quantize(CENT, rounding=ROUND_HALF_UP)


def kind(value: Any) -> str:
    found = str(value or "").strip().lower()
    if not _KIND.match(found):
        raise Rejected("kind", "invalid_item_kind")
    return found


def status(value: Any) -> str:
    if value not in e.ITEM_STATUSES:
        raise Rejected("status", "invalid")
    return value


def tags(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise Rejected("tags", "invalid")
    out: list[str] = []
    for raw in value:
        t = text(raw, "tags", 32).lower()
        if t and t not in out:
            out.append(t)
    if len(out) > MAX_TAGS:
        raise Rejected("tags", "too_many")
    return out


def options(value: Any) -> list[dict[str, Any]]:
    """What variants may differ by, such as ``[{"name": "size", "values": ["S", "M", "L"]}]``."""
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > MAX_OPTIONS:
        raise Rejected("options", "too_many" if isinstance(value, list) else "invalid")
    out, names = [], set()
    for i, raw in enumerate(value):
        if not isinstance(raw, Mapping):
            raise Rejected(f"options.{i}", "invalid")
        name = text(raw.get("name"), f"options.{i}.name", 40, required=True)
        if name.lower() in names:
            raise Rejected(f"options.{i}.name", "duplicate")
        names.add(name.lower())
        values = raw.get("values")
        if not isinstance(values, list) or not values or len(values) > MAX_VALUES:
            raise Rejected(f"options.{i}.values", "invalid")
        found: list[str] = []
        for v in values:
            t = text(v, f"options.{i}.values", 60, required=True)
            if t in found:
                raise Rejected(f"options.{i}.values", "duplicate")
            found.append(t)
        out.append({"name": name, "values": found})
    return out


def variant_options(declared: Sequence[Mapping[str, Any]], given: Any, field: str = "options") -> dict[str, str]:
    """A variant's options: one declared value for each of the item's options."""
    given = given or {}
    if not isinstance(given, Mapping):
        raise Rejected(field, "invalid")
    names = {o["name"]: o["values"] for o in declared}
    if set(given) != set(names):
        raise Rejected(field, "options_mismatch")
    for name, value in given.items():
        if value not in names[name]:
            raise Rejected(field, "options_mismatch")
    return {name: given[name] for name in names}


def details(item_kind: str, value: Any) -> dict[str, Any]:
    """The kind's own parts. Physical: ``weight_grams``, ``length_cm``, ``width_cm``, ``height_cm``. Service:
    ``duration_minutes``, ``capacity`` (how many at a time), ``where`` (``on_site``, ``at_customer`` or
    ``online``) and ``hours`` (when it is booked: see ``hours``). Digital and other kinds keep none."""
    value = value or {}
    if not isinstance(value, Mapping):
        raise Rejected("details", "invalid")
    allowed: dict[str, Any] = {}
    if item_kind == e.SERVICE:
        allowed = {"duration_minutes": (1, 60 * 24 * 365), "capacity": (1, 100000)}
        if "where" in value and value["where"] not in ("", None, "on_site", "at_customer", "online"):
            raise Rejected("details.where", "invalid")
    elif item_kind != e.DIGITAL:
        allowed = {"weight_grams": (0, 10**9), "length_cm": (0, 10**6), "width_cm": (0, 10**6),
                   "height_cm": (0, 10**6)}
    out: dict[str, Any] = {}
    for key, raw in value.items():
        if key == "where" and item_kind == e.SERVICE:
            if raw:
                out["where"] = raw
            continue
        if key == "hours" and item_kind == e.SERVICE:
            if raw:
                out["hours"] = hours(raw)
            continue
        if key not in allowed:
            raise Rejected(f"details.{key}", "not_a_field")
        if raw in (None, ""):
            continue
        low, high = allowed[key]
        number = _number(raw, f"details.{key}", "invalid")
        if number != number.to_integral_value() or not (low <= number <= high):
            raise Rejected(f"details.{key}", "invalid")
        out[key] = int(number)
    return out


_TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def minutes_of(hhmm: str) -> int:
    hh, mm = hhmm.split(":")
    return int(hh) * 60 + int(mm)


def hours(value: Any) -> list[dict[str, Any]]:
    """When a service is booked, in the place's time zone: up to 14 windows such as
    ``{"days": [0, 1, 2, 3, 4], "from": "09:00", "to": "17:00"}`` (days 0 Monday to 6 Sunday). A service with
    hours is bought for one of its slots, each ``duration_minutes`` long from the start of a window."""
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) > 14:
        raise Rejected("details.hours", "invalid")
    out = []
    for w in value:
        if not isinstance(w, Mapping):
            raise Rejected("details.hours", "invalid")
        days = w.get("days")
        start, end = str(w.get("from") or ""), str(w.get("to") or "")
        if (not isinstance(days, Sequence) or isinstance(days, (str, bytes)) or not days
                or any(isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6 for d in days)):
            raise Rejected("details.hours", "invalid_days")
        if not _TIME.match(start) or not _TIME.match(end) or minutes_of(start) >= minutes_of(end):
            raise Rejected("details.hours", "invalid_opening_hours")
        out.append({"days": sorted(set(days)), "from": start, "to": end})
    return out


def field_def(key: Any, label: Any, kind_: Any, choices: Any) -> tuple[str, str, str, list[str]]:
    found_key = str(key or "").strip().lower()
    if not _KEY.match(found_key):
        raise Rejected("key", "invalid_field_key")
    if kind_ not in e.FIELD_KINDS:
        raise Rejected("kind", "invalid")
    found_choices: list[str] = []
    if kind_ == e.CHOICE:
        if not isinstance(choices, list) or not choices or len(choices) > 50:
            raise Rejected("choices", "invalid")
        for c in choices:
            t = text(c, "choices", 60, required=True)
            if t not in found_choices:
                found_choices.append(t)
    return found_key, text(label, "label", 80, required=True), kind_, found_choices


def attributes(fields: Iterable[e.Field], value: Any, *, partial: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """An item's extra fields, checked against the place's: numbers, ISO dates, true or false, or one of the
    choices. Unknown keys are refused, so a typo never loses data quietly."""
    value = dict(partial or {}) | dict(value or {})
    known = {f.key: f for f in fields}
    out: dict[str, Any] = {}
    for key, raw in value.items():
        f = known.get(key)
        where = f"attributes.{key}"
        if f is None:
            raise Rejected(where, "not_a_field")
        if raw in (None, ""):
            continue
        if f.kind == e.TEXT:
            out[key] = text(raw, where, MAX_ATTRIBUTE_TEXT)
        elif f.kind == e.NUMBER:
            out[key] = str(_number(raw, where, "invalid"))
        elif f.kind == e.DATE:
            try:
                out[key] = date.fromisoformat(str(raw)).isoformat()
            except ValueError:
                raise Rejected(where, "invalid_date") from None
        elif f.kind == e.FLAG:
            if not isinstance(raw, bool):
                raise Rejected(where, "invalid")
            out[key] = raw
        else:
            if raw not in f.choices:
                raise Rejected(where, "invalid")
            out[key] = raw
    for f in known.values():
        if f.required and f.key not in out:
            raise Rejected(f"attributes.{f.key}", "required")
    return out


def level(on_hand: Decimal, reorder: Decimal | None) -> str:
    """``out`` (nothing left), ``low`` (at or under the reorder level) or ``ok``."""
    if on_hand <= 0:
        return e.OUT
    if reorder is not None and on_hand <= reorder:
        return e.LOW
    return e.OK


def first_expiring(batches: Sequence[e.Batch], wanted: Decimal) -> list[tuple[e.Batch, Decimal]]:
    """Take ``wanted`` from batches, those that expire first first (no expiry last). What batches cannot cover is
    taken from the last one, which goes below zero, since a place sells what is on the shelf."""
    order = sorted(batches, key=lambda b: (b.expiry_date is None, b.expiry_date or date.max, b.created_at or 0))
    out: list[tuple[e.Batch, Decimal]] = []
    left = wanted
    for b in order:
        if left <= 0:
            break
        take = min(left, max(b.on_hand, e.ZERO))
        if take > 0:
            out.append((b, take))
            left -= take
    if left > 0 and order:
        if out:
            b, q = out[-1]
            out[-1] = (b, q + left)
        else:
            out.append((order[-1], left))
    return out


def depth_ok(parent: UUID | None, parents: Mapping[UUID, UUID | None], moving: UUID | None = None,
             below: int = 1) -> bool:
    """Whether a category may sit under ``parent``: not inside itself, and at most MAX_DEPTH levels with the
    ``below`` levels it brings."""
    level_, seen, at = 1, set(), parent
    while at is not None:
        if at == moving or at in seen:
            return False
        seen.add(at)
        level_ += 1
        at = parents.get(at)
    return level_ - 1 + below <= MAX_DEPTH


def url(value: Any) -> str:
    found = text(value, "url", 2000, required=True)
    if not found.startswith("https://"):
        raise Rejected("url", "invalid_url")
    return found


def media(values: Any) -> list[dict[str, Any]]:
    """An item's media, in order: ``[{"file": id, "caption": "", "alt": "", "match": {"colour": "Red"}}]``. The
    first picture is the cover. ``match`` ties an entry to the variants (or the item's own fields) it shows: an
    entry matches when each of its keys has that value, so ``{"colour": "Red"}`` shows for every red size. An entry
    without ``match`` shows for all. The file is checked by the caller, which also says its kind."""
    if values in (None, ""):
        return []
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)) or len(values) > MAX_MEDIA:
        raise Rejected("media", "too_many" if isinstance(values, Sequence) else "invalid")
    out: list[dict[str, Any]] = []
    for v in values:
        if not isinstance(v, Mapping):
            raise Rejected("media", "invalid")
        try:
            fid = str(uuid.UUID(str(v.get("file"))))
        except ValueError:
            raise Rejected("media", "invalid") from None
        if any(m["file"] == fid for m in out):
            continue
        found = v.get("match") or {}
        if not isinstance(found, Mapping) or len(found) > MAX_MATCH:
            raise Rejected("media", "invalid_match")
        match = {}
        for key, value in found.items():
            key, value = str(key).strip().lower(), str(value).strip()
            if not key or len(key) > 40 or not value or len(value) > 80:
                raise Rejected("media", "invalid_match")
            match[key] = value
        out.append({"file": fid, "caption": text(v.get("caption"), "media", 200),
                    "alt": text(v.get("alt"), "media", 200), "match": match})
    return out


def matches(entry: Mapping[str, Any], options: Mapping[str, str], attributes: Mapping[str, Any]) -> bool:
    """Whether a media entry shows for a variant with these options, of an item with these fields. Names and
    values are compared without regard to case."""
    found = {str(k).lower(): str(v).lower() for k, v in options.items()}
    found.update({str(k).lower(): str(v).lower() for k, v in attributes.items()
                  if str(k).lower() not in found and v not in (None, "")})
    return all(found.get(k) == str(v).lower() for k, v in (entry.get("match") or {}).items())


def media_for(item_media: list[dict[str, Any]], options: Mapping[str, str], attributes: Mapping[str, Any]
              ) -> list[dict[str, Any]]:
    """What a variant shows: the entries made for it first, then those for everyone."""
    own = [m for m in item_media if m.get("match") and matches(m, options, attributes)]
    return own + [m for m in item_media if not m.get("match")]
