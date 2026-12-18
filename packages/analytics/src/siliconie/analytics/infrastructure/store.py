"""Analytics' records in Django. Counting happens here, in the database, rather than in Python."""
from __future__ import annotations

from dataclasses import fields
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Min, Q, Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_E = [f.name for f in fields(e.Event)]
_S = [f.name for f in fields(e.Session)]
_BOTS = Q(bot=False)


def _event(r: m.Event) -> e.Event:
    return e.Event(**{k: getattr(r, k) for k in _E})


def _session(r: m.Session) -> e.Session:
    return e.Session(**{k: getattr(r, k) for k in _S})


def _span(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


class Events:
    def add_many(self, items: list[e.Event]) -> None:
        m.Event.objects.bulk_create([m.Event(**{k: getattr(x, k) for k in _E}) for x in items])

    def of_keys(self, keys: list[str], limit: int) -> list[e.Event]:
        keys = [k for k in keys if k]
        return [_event(r) for r in m.Event.objects.filter(key__in=keys).order_by("at")[:limit]] if keys else []

    def of_visitors(self, visitors: list[UUID], limit: int) -> list[e.Event]:
        if not visitors:
            return []
        return [_event(r) for r in m.Event.objects.filter(visitor__in=visitors).order_by("at")[:limit]]

    def forget(self, keys: list[str], visitors: list[UUID]) -> int:
        keys = [k for k in keys if k]
        query = Q(pk__in=[])
        if keys:
            query |= Q(key__in=keys)
        if visitors:
            query |= Q(visitor__in=visitors)
        return m.Event.objects.filter(query).delete()[0]

    def delete_before(self, at: datetime) -> int:
        return m.Event.objects.filter(at__lt=at).delete()[0]

    def item_days(self, day: date) -> list[e.ItemDay]:
        start, end = _span(day)
        # What browsers report is counted once per person a day (their key, else their visitor, else their
        # session); events from nobody we can tell apart are not counted. What the server saw counts in full.
        anyone = Q(key="") & Q(visitor__isnull=True)
        rows = (m.Event.objects.filter(_BOTS, at__gte=start, at__lt=end).exclude(subject_id="")
                .values("subject_type", "subject_id", "container_id", "kind")
                .annotate(server=Count("id", filter=Q(source=e.SERVER)), revenue=Sum("value"),
                          keys=Count("key", distinct=True, filter=Q(source=e.BROWSER) & ~Q(key="")),
                          visitors=Count("visitor", distinct=True, filter=Q(source=e.BROWSER, key="")),
                          sessions=Count("session", distinct=True, filter=Q(source=e.BROWSER) & anyone)))
        out: dict[tuple[str, str, Any], e.ItemDay] = {}
        for r in rows:
            n = r["server"] + r["keys"] + r["visitors"] + r["sessions"]
            if not n:
                continue
            k = (r["subject_type"], r["subject_id"], r["container_id"])
            item = out.setdefault(k, e.ItemDay(day=day, subject_type=k[0], subject_id=k[1], container_id=k[2]))
            item.counts[r["kind"]] = n
            if r["kind"] == e.PURCHASE and r["revenue"] is not None:
                item.revenue += Decimal(r["revenue"])
        people = (m.Event.objects.filter(_BOTS, at__gte=start, at__lt=end).exclude(subject_id="")
                  .values("subject_type", "subject_id", "container_id")
                  .annotate(v=Count("visitor", distinct=True), k=Count("key", distinct=True)))
        for r in people:
            found = out.get((r["subject_type"], r["subject_id"], r["container_id"]))
            if found is not None:
                found.visitors = max(r["v"], r["k"])
        return list(out.values())

    def search_days(self, day: date) -> list[e.SearchDay]:
        start, end = _span(day)
        rows = (m.Event.objects.filter(_BOTS, at__gte=start, at__lt=end).exclude(query="")
                .values("container_id", "query")
                .annotate(searches=Count("id", filter=Q(kind=e.SEARCH)),
                          zero=Count("id", filter=Q(kind=e.SEARCH, results=0)),
                          clicks=Count("id", filter=Q(kind=e.CLICK))))
        return [e.SearchDay(day=day, container_id=r["container_id"], query=r["query"], searches=r["searches"],
                            zero_results=r["zero"], clicks=r["clicks"]) for r in rows if r["searches"] or r["clicks"]]

    def baskets(self, kind: str, since: datetime, by: str, limit: int) -> list[list[tuple[str, str]]]:
        column = "session" if by == "session" else "key"
        rows = (m.Event.objects.filter(_BOTS, kind=kind, at__gte=since).exclude(subject_id="")
                .exclude(**{f"{column}__isnull": True} if column == "session" else {column: ""})
                .values_list(column, "subject_type", "subject_id").order_by(column)[:limit])
        out: dict[Any, list[tuple[str, str]]] = {}
        for owner, subject_type, subject_id in rows:
            out.setdefault(owner, []).append((subject_type, subject_id))
        return [b for b in out.values() if len(set(b)) > 1]

    def recent_of_key(self, key: str, since: datetime, limit: int) -> list[e.Event]:
        if not key:
            return []
        return [_event(r) for r in m.Event.objects.filter(key=key, at__gte=since).order_by("-at")[:limit]]

    def traffic(self, since: datetime, until: datetime, container: UUID | None) -> dict[str, Any]:
        events = m.Event.objects.filter(at__gte=since, at__lt=until)
        if container is not None:
            events = events.filter(container_id=container)
        human = events.filter(bot=False)
        sessions = m.Session.objects.filter(started_at__gte=since, started_at__lt=until, bot=False)
        routes = (human.filter(kind=e.PAGE_VIEW).values("route").annotate(n=Count("id")).order_by("-n")[:20])
        devices = sessions.values("device").annotate(n=Count("id")).order_by("-n")
        return {"page_views": human.filter(kind=e.PAGE_VIEW).count(), "sessions": sessions.count(),
                "visitors": sessions.values("visitor").distinct().count(),
                "bot_events": events.filter(bot=True).count(),
                "errors": human.filter(kind=e.ERROR).count(),
                "routes": [{"route": r["route"], "views": r["n"]} for r in routes],
                "devices": [{"device": r["device"] or "unknown", "sessions": r["n"]} for r in devices]}

    def retention(self, since: datetime, weeks: int) -> list[dict[str, Any]]:
        """Of the people first seen each week, how many came back in each later week."""
        first = dict(m.Event.objects.filter(_BOTS, at__gte=since).exclude(key="").values("key")
                     .annotate(f=Min("at")).values_list("key", "f"))
        if not first:
            return []
        active: dict[str, set[int]] = {}
        for key, at in m.Event.objects.filter(_BOTS, at__gte=since, key__in=list(first)).values_list("key", "at"):
            active.setdefault(key, set()).add((at - since).days // 7)
        out = []
        for week in range(weeks):
            cohort = [k for k, f in first.items() if (f - since).days // 7 == week]
            if not cohort:
                continue
            back = [sum(1 for k in cohort if week + n in active.get(k, ())) for n in range(1, weeks - week)]
            out.append({"week": (since + timedelta(weeks=week)).date().isoformat(), "people": len(cohort),
                        "returned": back})
        return out

    def exposures(self, code: str, since: datetime) -> list[dict[str, Any]]:
        seen: dict[str, set[str]] = {}
        rows = (m.Event.objects.filter(kind=e.EXPOSURE, component=f"experiment.{code}", at__gte=since)
                .values_list("props", "key", "visitor"))
        for props, key, visitor in rows:
            who = key or (str(visitor) if visitor else "")
            if who and isinstance(props, dict) and isinstance(props.get("variant"), str):
                seen.setdefault(props["variant"], set()).add(who)
        everyone = set().union(*seen.values()) if seen else set()
        bought: set[str] = set()
        if everyone:
            keys = [w for w in everyone if len(w) == 32 and "-" not in w]
            visitors = [w for w in everyone if "-" in w]
            rows = m.Event.objects.filter(Q(key__in=keys) | Q(visitor__in=visitors), kind=e.PURCHASE, at__gte=since)
            for key, visitor in rows.values_list("key", "visitor"):
                bought.add(key or str(visitor))
        return [{"variant": v, "exposed": len(who), "converted": len(who & bought)} for v, who in sorted(seen.items())]


class Sessions:
    def get(self, session_id: UUID) -> e.Session | None:
        r = m.Session.objects.filter(id=session_id).first()
        return _session(r) if r else None

    def add(self, item: e.Session) -> None:
        m.Session.objects.create(**{k: getattr(item, k) for k in _S})

    def save(self, item: e.Session) -> None:
        m.Session.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _S if k != "id"})

    def forget(self, keys: list[str], visitors: list[UUID]) -> None:
        keys = [k for k in keys if k]
        query = Q(pk__in=[])
        if keys:
            query |= Q(key__in=keys)
        if visitors:
            query |= Q(visitor__in=visitors)
        m.Session.objects.filter(query).delete()

    def delete_before(self, at: datetime) -> int:
        return m.Session.objects.filter(last_seen_at__lt=at).delete()[0]


class Links:
    def seen(self, visitor: UUID, person: UUID, key: str, at: datetime) -> bool:
        updated = m.Link.objects.filter(visitor=visitor, person_id=person).update(last_at=at, key=key)
        if updated:
            return False
        try:
            with transaction.atomic():
                m.Link.objects.create(visitor=visitor, person_id=person, key=key, first_at=at, last_at=at)
        except IntegrityError:
            return False
        return True

    def of_person(self, person: UUID) -> list[e.Link]:
        return [e.Link(visitor=r.visitor, person_id=r.person_id, key=r.key, first_at=r.first_at, last_at=r.last_at)
                for r in m.Link.objects.filter(person_id=person)]

    def delete_person(self, person: UUID) -> None:
        m.Link.objects.filter(person_id=person).delete()


class Consents:
    def get(self, person: UUID) -> e.Consent | None:
        r = m.Consent.objects.filter(person_id=person).first()
        return e.Consent(person_id=r.person_id, level=r.level, at=r.at) if r else None

    def save(self, item: e.Consent) -> None:
        m.Consent.objects.update_or_create(person_id=item.person_id, defaults={"level": item.level, "at": item.at})

    def delete(self, person: UUID) -> None:
        m.Consent.objects.filter(person_id=person).delete()


class Batches:
    def first_time(self, batch: UUID, at: datetime) -> bool:
        try:
            with transaction.atomic():
                m.Batch.objects.create(id=batch, received_at=at)
        except IntegrityError:
            return False
        return True

    def delete_before(self, at: datetime) -> int:
        return m.Batch.objects.filter(received_at__lt=at).delete()[0]


class ItemDays:
    def replace(self, day: date, rows: list[e.ItemDay]) -> None:
        with transaction.atomic():
            m.ItemDay.objects.filter(day=day).delete()
            m.ItemDay.objects.bulk_create([m.ItemDay(day=r.day, subject_type=r.subject_type, subject_id=r.subject_id,
                                                     container_id=r.container_id, counts=r.counts,
                                                     visitors=r.visitors, revenue=r.revenue) for r in rows])

    def between(self, since: date, until: date, *, container: UUID | None = None, subject_type: str = "",
                subjects: list[str] | None = None) -> list[e.ItemDay]:
        rows = m.ItemDay.objects.filter(day__gte=since, day__lte=until)
        if container is not None:
            rows = rows.filter(container_id=container)
        if subject_type:
            rows = rows.filter(subject_type=subject_type)
        if subjects is not None:
            rows = rows.filter(subject_id__in=subjects)
        return [e.ItemDay(day=r.day, subject_type=r.subject_type, subject_id=r.subject_id,
                          container_id=r.container_id, counts=r.counts, visitors=r.visitors, revenue=r.revenue)
                for r in rows.order_by("day")[:100000]]


class SearchDays:
    def replace(self, day: date, rows: list[e.SearchDay]) -> None:
        with transaction.atomic():
            m.SearchDay.objects.filter(day=day).delete()
            m.SearchDay.objects.bulk_create([m.SearchDay(day=r.day, container_id=r.container_id, query=r.query,
                                                         searches=r.searches, zero_results=r.zero_results,
                                                         clicks=r.clicks) for r in rows])

    def between(self, since: date, until: date, *, container: UUID | None = None) -> list[e.SearchDay]:
        rows = m.SearchDay.objects.filter(day__gte=since, day__lte=until)
        if container is not None:
            rows = rows.filter(container_id=container)
        return [e.SearchDay(day=r.day, container_id=r.container_id, query=r.query, searches=r.searches,
                            zero_results=r.zero_results, clicks=r.clicks) for r in rows.order_by("day")[:100000]]


class Pairs:
    def replace(self, kind: str, rows: list[e.Pair]) -> None:
        with transaction.atomic():
            m.Pair.objects.filter(kind=kind).delete()
            m.Pair.objects.bulk_create([m.Pair(subject_type=r.subject_type, a=r.a, b=r.b, kind=r.kind, score=r.score)
                                        for r in rows], batch_size=2000)

    def of(self, subject_type: str, ids: list[str], limit: int) -> list[e.Pair]:
        rows = m.Pair.objects.filter(subject_type=subject_type, a__in=ids).order_by("-score")[:limit]
        return [e.Pair(subject_type=r.subject_type, a=r.a, b=r.b, kind=r.kind, score=r.score) for r in rows]


class Experiments:
    def get(self, code: str) -> e.Experiment | None:
        r = m.Experiment.objects.filter(code=code).first()
        return e.Experiment(id=r.id, code=r.code, name=r.name, variants=r.variants, active=r.active,
                            created_at=r.created_at) if r else None

    def add(self, item: e.Experiment) -> None:
        m.Experiment.objects.create(id=item.id, code=item.code, name=item.name, variants=item.variants,
                                    active=item.active, created_at=item.created_at)

    def save(self, item: e.Experiment) -> None:
        m.Experiment.objects.filter(id=item.id).update(name=item.name, variants=item.variants, active=item.active)

    def all(self) -> list[e.Experiment]:
        return [e.Experiment(id=r.id, code=r.code, name=r.name, variants=r.variants, active=r.active,
                             created_at=r.created_at) for r in m.Experiment.objects.order_by("-created_at")[:200]]


@plugin("django", default=True)
class DjangoStore(Store):
    events = Events()
    sessions = Sessions()
    links = Links()
    consents = Consents()
    batches = Batches()
    item_days = ItemDays()
    search_days = SearchDays()
    pairs = Pairs()
    experiments = Experiments()

    def secret(self) -> bytes:
        return ("siliconie.analytics:" + settings.SECRET_KEY).encode()
