"""How surfacing's records are shown. Pictures are given as short-lived links."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from ..domain import entities as e


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(value.quantize(Decimal("0.01")))


def links(place: UUID, file_ids: list[str]) -> list[str]:
    """Short-lived links to a place's pictures; a picture that is gone is left out."""
    from siliconie.kernel import NotFound
    from siliconie.kernel.isolation import system_context
    from siliconie.storage.interface import api as storage

    out: list[str] = []
    if not file_ids:
        return out
    with system_context(place) as ctx:
        for f in file_ids:
            try:
                out.append(storage.link(ctx, UUID(str(f)))["url"])
            except (NotFound, ValueError):
                continue
    return out


def brief(x: e.Listing, *, score: float | None = None, distance_km: float | None = None,
          sellers: list[e.Listing] | None = None, promoted: bool = False) -> dict[str, Any]:
    cover = links(x.container_id, x.pictures[:1])
    out = {"id": x.id, "place": x.container_id, "source_type": x.source_type, "source_id": x.source_id,
           "title": x.title, "kind": x.kind, "currency": x.currency, "price": money(x.price),
           "price_to": money(x.price_to), "picture": cover[0] if cover else None, "category": x.category,
           "available": x.available, "rating": None if x.rating is None else str(x.rating), "ratings": x.ratings,
           "city": x.city, "link": x.link, "action": x.action, "promoted": promoted}
    if score is not None:
        out["score"] = score
    if distance_km is not None:
        out["distance_km"] = distance_km
    if sellers:
        priced = [s for s in sellers if s.price is not None]
        out["sellers"] = {"count": len({s.container_id for s in sellers}),
                          "lowest": money(min(s.price for s in priced)) if priced else None}
    return out


def media(place: UUID, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Media with short-lived links; one whose file is gone is left out."""
    urls = links(place, [m["file"] for m in entries])
    if len(urls) == len(entries):
        return [{**m, "url": u} for m, u in zip(entries, urls)]
    out = []
    for m in entries:
        found = links(place, [m["file"]])
        if found:
            out.append({**m, "url": found[0]})
    return out


def listing(x: e.Listing, publications: list[e.Publication] | None = None, *, staff: bool = False
            ) -> dict[str, Any]:
    out = {**brief(x), "summary": x.summary, "pictures": links(x.container_id, x.pictures),
           "media": media(x.container_id, x.media), "branding": media(x.container_id, x.branding), "tags": x.tags,
           "brand": x.brand, "unit": x.unit, "attributes": x.attributes, "status": x.status,
           "published_at": x.published_at, "updated_at": x.updated_at, "views": x.views}
    if staff:
        out["reason"] = x.reason or None
        out["spaces"] = [{"space": p.space, "scope": p.scope or None} for p in publications or []]
        out["created_at"] = x.created_at
    return out


def found(f: Any) -> dict[str, Any]:
    return brief(f.listing, score=f.score, distance_km=f.distance_km, sellers=f.sellers, promoted=f.promoted)


def storefront(s: e.Storefront) -> dict[str, Any]:
    picture = links(s.container_id, [s.picture]) if s.picture else []
    return {"place": s.container_id, "name": s.name, "about": s.about, "picture": picture[0] if picture else None,
            "picture_file": s.picture or None, "city": s.city, "latitude": s.latitude, "longitude": s.longitude,
            "active": s.active, "media": media(s.container_id, s.media)}


def collection(c: e.Collection, listings: dict[UUID, e.Listing] | None = None, *, live_only: bool = True
               ) -> dict[str, Any]:
    out = {"id": c.id, "place": c.container_id, "title": c.title, "about": c.about, "active": c.active,
           "position": c.position, "count": len(c.listings)}
    if listings is not None:
        out["listings"] = [brief(listings[i]) for i in c.listings
                           if i in listings and (not live_only or listings[i].status == e.ACTIVE)]
    else:
        out["listing_ids"] = c.listings
    return out


def promotion(p: e.Promotion, listing: e.Listing | None = None) -> dict[str, Any]:
    return {"id": p.id, "listing": p.listing_id, "title": listing.title if listing else None, "space": p.space,
            "scope": p.scope or None, "starts_at": p.starts_at, "ends_at": p.ends_at, "position": p.position,
            "note": p.note, "by": p.by}
