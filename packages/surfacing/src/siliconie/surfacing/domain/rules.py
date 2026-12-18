"""Surfacing's rules: what titles, spaces, places on a map and searches may be; which listings are the same
product; how far apart two places are; and how a listing scores."""
from __future__ import annotations

import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from . import entities as e
from .errors import Rejected

MAX_TEXT = 200
MAX_TAGS = 20
MAX_PICTURES = 12
MAX_MEDIA = 24
IMAGE, VIDEO = "image", "video"
MAX_COLLECTION = 200
MAX_COLLECTIONS = 50
MAX_QUERY = 200
MAX_WORDS = 12
MAX_RADIUS_KM = 500
_WORD = re.compile(r"\w+", re.UNICODE)
_SPACE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split()) if limit <= 300 else str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def space(value: Any) -> str:
    found = str(value or "").strip()
    if not _SPACE.match(found):
        raise Rejected("space", "invalid")
    return found


def coordinate(value: Any, field: str, limit: float) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = float(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid") from None
    if not math.isfinite(found) or abs(found) > limit:
        raise Rejected(field, "invalid")
    return round(found, 6)


def location(latitude: Any, longitude: Any) -> tuple[float | None, float | None]:
    lat, lng = coordinate(latitude, "latitude", 90), coordinate(longitude, "longitude", 180)
    if (lat is None) != (lng is None):
        raise Rejected("latitude" if lat is None else "longitude", "required")
    return lat, lng


def money(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        raise Rejected(field, "invalid_price")
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "invalid_price") from None
    if not found.is_finite() or found < 0:
        raise Rejected(field, "invalid_price")
    return found


def words(value: str) -> list[str]:
    """The words of a search, lower-cased, at most twelve."""
    return [w.lower() for w in _WORD.findall(value or "")][:MAX_WORDS]


def prefix_query(value: str) -> str:
    """A full-text query that matches every word, each also as the start of a longer word: "sod 500" finds
    "Soda 500ml"."""
    return " & ".join(f"{w}:*" for w in words(value))


def key(value: str) -> str:
    """A name made comparable: lower-case words joined by single spaces."""
    return " ".join(words(value))


def category_key(path: Iterable[str]) -> str:
    return "/".join(key(p) for p in path if key(p))


def group_key(barcode: str, title: str, brand: str, unit: str) -> str:
    """Listings that are the same product: the same barcode, or else the same name, brand and unit."""
    code = re.sub(r"\D", "", barcode or "")
    if len(code) >= 8:
        return f"b:{code}"
    name = key(title)
    return f"n:{name}|{key(brand)}|{key(unit)}" if name else ""


def tags(values: Any) -> list[str]:
    found: list[str] = []
    for v in values or []:
        t = key(str(v))[:40]
        if t and t not in found:
            found.append(t)
    return found[:MAX_TAGS]


def engagement_score(counts: dict[str, Any], ratings: int = 0) -> float:
    """One number from what people did with a listing: saves count most, then shares and ratings, then likes."""
    return float(int(counts.get("reactions_total") or 0) + 3 * int(counts.get("bookmarks") or 0)
                 + 2 * int(counts.get("shares") or 0) + 2 * int(ratings or 0))


def _scale(value: float, top: float) -> float:
    return min(1.0, math.log1p(max(0.0, value)) / math.log1p(top))


def score(w: e.Weights, listing: e.Listing, *, match: float, at: datetime, promoted: bool) -> float:
    """A listing's score: how well it matches (0 to 1), how new it is, what people did with it, how often it was
    opened, whether it can be had now, and whether it is featured, each weighed as the platform says."""
    age = max(0.0, (at - (listing.published_at or listing.created_at or at)).total_seconds() / 86400)
    fresh = 1 / (1 + age / max(1.0, w.fresh_days))
    return round(w.text * match + w.fresh * fresh + w.engagement * _scale(listing.engagement, 200)
                 + w.views * _scale(listing.views, 2000) + w.available * (0 if listing.available is False else 1)
                 + w.promoted * (1 if promoted else 0), 4)


def group(listings: list[tuple[e.Listing, float]]) -> list[tuple[e.Listing, float, list[e.Listing]]]:
    """Results with the same product put together, in score order: the best-scoring listing stands for the group,
    with every listing of it (cheapest first)."""
    seen: dict[str, list[e.Listing]] = {}
    order: list[tuple[e.Listing, float, str]] = []
    for listing, s in listings:
        k = listing.group_key or f"id:{listing.id}"
        if k not in seen:
            seen[k] = []
            order.append((listing, s, k))
        seen[k].append(listing)
    big = Decimal("1e30")
    return [(lead, s, sorted(seen[k], key=lambda x: x.price if x.price is not None else big)) for lead, s, k in order]


def media(values: Any, field: str = "media") -> list[dict[str, Any]]:
    """Pictures and videos in order: ``[{"file": id, "caption": "", "alt": "", "match": {"colour": "Red"}}]``.
    ``match`` ties an entry to the variants it shows for (each key having that value); without it, it shows for
    all. Each file is checked by the caller, which also says its kind."""
    import uuid

    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > MAX_MEDIA:
        raise Rejected(field, "too_many" if isinstance(values, list) else "invalid")
    out: list[dict[str, Any]] = []
    for v in values:
        if not isinstance(v, dict):
            raise Rejected(field, "invalid")
        try:
            fid = str(uuid.UUID(str(v.get("file"))))
        except ValueError:
            raise Rejected(field, "invalid") from None
        if any(m["file"] == fid for m in out):
            continue
        found = v.get("match") or {}
        if not isinstance(found, dict) or len(found) > 6:
            raise Rejected(field, "invalid_match")
        match = {}
        for key, value in found.items():
            key, value = str(key).strip().lower(), str(value).strip()
            if not key or len(key) > 40 or not value or len(value) > 80:
                raise Rejected(field, "invalid_match")
            match[key] = value
        out.append({"file": fid, "caption": text(v.get("caption"), field, 200),
                    "alt": text(v.get("alt"), field, 200), "match": match})
    return out


def source_media(values: Any) -> list[dict[str, Any]]:
    """A source's media as given, kept to what showing needs."""
    out = []
    for v in values or []:
        if isinstance(v, dict) and v.get("file"):
            out.append({"file": str(v["file"]), "kind": VIDEO if v.get("kind") == VIDEO else IMAGE,
                        "caption": str(v.get("caption") or "")[:200], "alt": str(v.get("alt") or "")[:200],
                        "match": {str(k)[:40]: str(x)[:80] for k, x in dict(v.get("match") or {}).items()}})
    return out[:MAX_MEDIA]
