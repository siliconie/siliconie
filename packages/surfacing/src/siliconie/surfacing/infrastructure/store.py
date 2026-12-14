"""The Django store. Search is PostgreSQL full text over each listing's document (every word also matching as the
start of a longer one), with trigram word similarity for typos where the pg_trgm extension is installed."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector, TrigramWordSimilarity
from django.db import connection
from django.db.models import F, Q, Value

from siliconie.kernel import plugin

from siliconie.geo.interface import api as geo

from ..application.ports import Store
from ..domain import entities as e
from ..domain import rules
from . import models as m

_TRIGRAMS: bool | None = None


def trigrams() -> bool:
    """Is pg_trgm installed? Asked once."""
    global _TRIGRAMS
    if _TRIGRAMS is None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
            _TRIGRAMS = cursor.fetchone() is not None
    return _TRIGRAMS


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item, skip: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name not in skip}


class Listings:
    def _write(self, item: e.Listing) -> None:
        values = _values(item)
        values["category_key"] = rules.category_key(item.category)
        values["words"] = " ".join([item.title, item.brand, *item.tags, *item.category])[:2000]
        m.Listing.objects.update_or_create(id=item.id, defaults=values)
        middle = " ".join([*item.category, item.brand, *item.tags, item.unit])
        m.Listing.objects.filter(id=item.id).update(
            document=SearchVector(Value(item.title), weight="A", config="simple")
            + SearchVector(Value(middle), weight="B", config="simple")
            + SearchVector(Value(item.summary[:4000]), weight="C", config="simple"))

    def add(self, item: e.Listing) -> None:
        self._write(item)

    def save(self, item: e.Listing) -> None:
        self._write(item)

    def delete(self, listing_id: UUID) -> None:
        m.Listing.objects.filter(id=listing_id).delete()

    def get(self, listing_id: UUID) -> e.Listing | None:
        row = m.Listing.objects.filter(id=listing_id).first()
        return _record(e.Listing, row) if row else None

    def many(self, ids: list[UUID]) -> dict[UUID, e.Listing]:
        return {r.id: _record(e.Listing, r) for r in m.Listing.objects.filter(id__in=ids)}

    def of_source(self, source_type: str, source_id: str) -> e.Listing | None:
        row = m.Listing.objects.filter(source_type=source_type, source_id=source_id).first()
        return _record(e.Listing, row) if row else None

    def of_place(self, container_id: UUID, after: str | None, limit: int, *, status: str = "",
                 text: str = "") -> list[e.Listing]:
        rows = m.Listing.objects.filter(container_id=container_id)
        if status:
            rows = rows.filter(status=status)
        if text:
            rows = rows.filter(title__icontains=text)
        if after:
            rows = rows.filter(id__gt=after)
        return [_record(e.Listing, r) for r in rows.order_by("id")[:limit]]

    def all_ids(self, after: UUID | None, limit: int) -> list[e.Listing]:
        rows = m.Listing.objects.all()
        if after:
            rows = rows.filter(id__gt=after)
        return [_record(e.Listing, r) for r in rows.order_by("id")[:limit]]

    def _base(self, q: e.Query):
        rows = m.Listing.objects.filter(
            status=e.ACTIVE,
            id__in=m.Publication.objects.filter(space=q.space, scope=q.scope).values("listing_id"))
        if q.listings is not None:
            rows = rows.filter(id__in=q.listings)
        if q.exclude:
            rows = rows.exclude(id__in=q.exclude)
        if q.kinds:
            rows = rows.filter(kind__in=q.kinds)
        if q.category:
            rows = rows.filter(Q(category_key=q.category) | Q(category_key__startswith=q.category + "/"))
        if q.places:
            rows = rows.filter(container_id__in=q.places)
        if q.currency:
            rows = rows.filter(currency=q.currency)
        if q.price_from is not None:
            rows = rows.filter(Q(price_to__gte=q.price_from) | Q(price_to__isnull=True, price__gte=q.price_from))
        if q.price_to is not None:
            rows = rows.filter(price__lte=q.price_to)
        if q.available:
            rows = rows.exclude(available=False)
        for k, v in q.attributes.items():
            rows = rows.filter(attributes__contains={k: v})
        if q.near is not None and q.within_km:
            south, north, west, east = geo.box(q.near, q.within_km)
            rows = rows.filter(latitude__gte=south, latitude__lte=north, longitude__gte=west, longitude__lte=east)
        return rows

    def search(self, q: e.Query) -> list[tuple[e.Listing, float]]:
        rows = self._base(q)
        words = rules.prefix_query(q.text)
        if words:
            query = SearchQuery(words, search_type="raw", config="simple")
            rows = (rows.filter(document=query).annotate(rank=SearchRank(F("document"), query))
                    .order_by("-rank", "-published_at"))
        else:
            rows = rows.annotate(rank=Value(0.0)).order_by("-published_at")
        return [(_record(e.Listing, r), float(r.rank)) for r in rows[:q.limit]]

    def similar(self, q: e.Query) -> list[tuple[e.Listing, float]]:
        text = " ".join(rules.words(q.text))
        if not text or not trigrams():
            return []
        rows = (self._base(q).annotate(rank=TrigramWordSimilarity(text, "words")).filter(rank__gt=0.3)
                .order_by("-rank"))
        return [(_record(e.Listing, r), float(r.rank)) for r in rows[:q.limit]]

    def suggest(self, q: e.Query, limit: int) -> list[str]:
        words = rules.prefix_query(q.text)
        if not words:
            return []
        query = SearchQuery(words, search_type="raw", config="simple")
        titles = (self._base(q).filter(document=query).order_by("-engagement", "-views")
                  .values_list("title", flat=True)[:limit * 5])
        out: list[str] = []
        for t in titles:
            if t.lower() not in (x.lower() for x in out):
                out.append(t)
        return out[:limit]

    def viewed(self, listing_id: UUID) -> None:
        m.Listing.objects.filter(id=listing_id).update(views=F("views") + 1)

    def forget_person(self, person: UUID) -> int:
        return m.Listing.objects.filter(created_by=person).update(created_by=None)

    def by_person(self, person: UUID) -> list[e.Listing]:
        return [_record(e.Listing, r) for r in m.Listing.objects.filter(created_by=person).order_by("id")]


class Publications:
    def add(self, item: e.Publication) -> None:
        m.Publication.objects.get_or_create(listing_id=item.listing_id, space=item.space, scope=item.scope,
                                            defaults={"id": item.id, **_values(item, ("id", "listing_id",
                                                                                     "space", "scope"))})

    def delete(self, ids: list[UUID]) -> None:
        m.Publication.objects.filter(id__in=ids).delete()

    def of_listing(self, listing_id: UUID) -> list[e.Publication]:
        return [_record(e.Publication, r)
                for r in m.Publication.objects.filter(listing_id=listing_id).order_by("created_at")]

    def of_listings(self, ids: list[UUID]) -> list[e.Publication]:
        return [_record(e.Publication, r) for r in m.Publication.objects.filter(listing_id__in=ids)]


class Storefronts:
    def get(self, container_id: UUID) -> e.Storefront | None:
        row = m.Storefront.objects.filter(container_id=container_id).first()
        return _record(e.Storefront, row) if row else None

    def save(self, item: e.Storefront) -> None:
        m.Storefront.objects.update_or_create(container_id=item.container_id,
                                              defaults=_values(item, ("container_id",)))

    def many(self, ids: list[UUID]) -> dict[UUID, e.Storefront]:
        return {r.container_id: _record(e.Storefront, r) for r in m.Storefront.objects.filter(container_id__in=ids)}


class Collections:
    def add(self, item: e.Collection) -> None:
        m.Collection.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Collection) -> None:
        m.Collection.objects.filter(id=item.id).update(**_values(item))

    def delete(self, collection_id: UUID) -> None:
        m.Collection.objects.filter(id=collection_id).delete()

    def get(self, collection_id: UUID) -> e.Collection | None:
        row = m.Collection.objects.filter(id=collection_id).first()
        return _record(e.Collection, row) if row else None

    def of_place(self, container_id: UUID | None) -> list[e.Collection]:
        rows = m.Collection.objects.filter(container_id=container_id) if container_id is not None else \
            m.Collection.objects.filter(container_id__isnull=True)
        return [_record(e.Collection, r) for r in rows.order_by("position", "created_at")]

    def holding(self, listing_id: UUID) -> list[e.Collection]:
        return [_record(e.Collection, r) for r in m.Collection.objects.filter(listings__contains=[listing_id])]


class Promotions:
    def add(self, item: e.Promotion) -> None:
        m.Promotion.objects.create(id=item.id, **_values(item))

    def save(self, item: e.Promotion) -> None:
        m.Promotion.objects.filter(id=item.id).update(**_values(item))

    def delete(self, promotion_id: UUID) -> None:
        m.Promotion.objects.filter(id=promotion_id).delete()

    def get(self, promotion_id: UUID) -> e.Promotion | None:
        row = m.Promotion.objects.filter(id=promotion_id).first()
        return _record(e.Promotion, row) if row else None

    def of_space(self, space: str, scope: str) -> list[e.Promotion]:
        return [_record(e.Promotion, r)
                for r in m.Promotion.objects.filter(space=space, scope=scope).order_by("position", "created_at")]

    def live(self, space: str, scope: str, at: datetime) -> list[e.Promotion]:
        rows = m.Promotion.objects.filter(space=space, scope=scope, starts_at__lte=at).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=at))
        return [_record(e.Promotion, r) for r in rows.order_by("position", "created_at")]

    def of_listing(self, listing_id: UUID) -> list[e.Promotion]:
        return [_record(e.Promotion, r) for r in m.Promotion.objects.filter(listing_id=listing_id)]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.listings = Listings()
        self.publications = Publications()
        self.storefronts = Storefronts()
        self.collections = Collections()
        self.promotions = Promotions()
