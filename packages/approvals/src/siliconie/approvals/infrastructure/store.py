"""Approvals' records in Django."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_F = [f.name for f in fields(e.Flow)]
_R = [f.name for f in fields(e.Request)]
_D = [f.name for f in fields(e.Decision)]


def _kept(s: e.Step) -> dict[str, Any]:
    return {"title": s.title, "roles": s.roles, "people": [str(p) for p in s.people], "needed": s.needed,
            "above": None if s.above is None else str(s.above)}


def _step(d: dict[str, Any]) -> e.Step:
    return e.Step(title=d["title"], roles=d["roles"], people=[UUID(p) for p in d["people"]], needed=d["needed"],
                  above=None if d["above"] is None else Decimal(d["above"]))


def _flow(r: m.Flow) -> e.Flow:
    return e.Flow(**{**{k: getattr(r, k) for k in _F}, "steps": [_step(d) for d in r.steps]})


def _request(r: m.Request) -> e.Request:
    return e.Request(**{**{k: getattr(r, k) for k in _R}, "steps": [_step(d) for d in r.steps],
                        "barred": [UUID(p) for p in r.barred]})


def _values(item: e.Request) -> dict[str, Any]:
    at = item.step
    return {**{k: getattr(item, k) for k in _R}, "steps": [_kept(s) for s in item.steps],
            "barred": [str(p) for p in item.barred], "step_roles": at.roles if at else [],
            "step_people": [str(p) for p in at.people] if at else []}


def _decision(r: m.Decision) -> e.Decision:
    return e.Decision(**{k: getattr(r, k) for k in _D})


def _page(rows: Any, after: str | None, limit: int) -> list[e.Request]:
    return [_request(r) for r in (rows.filter(id__gt=after) if after else rows).order_by("id")[:limit]]


class Flows:
    def among(self, places: Iterable[UUID], subject_type: str) -> dict[UUID, e.Flow]:
        rows = m.Flow.objects.filter(container_id__in=list(places), subject_type=subject_type)
        return {r.container_id: _flow(r) for r in rows}

    def put(self, flow: e.Flow) -> None:
        values = {k: getattr(flow, k) for k in _F if k not in ("id", "container_id", "subject_type")}
        values["steps"] = [_kept(s) for s in flow.steps]
        m.Flow.objects.update_or_create(container_id=flow.container_id, subject_type=flow.subject_type,
                                        defaults=values, create_defaults={**values, "id": flow.id})

    def remove(self, place: UUID, subject_type: str) -> bool:
        return m.Flow.objects.filter(container_id=place, subject_type=subject_type).delete()[0] > 0


class Requests:
    def get(self, request_id: UUID) -> e.Request | None:
        r = m.Request.objects.filter(id=request_id).first()
        return _request(r) if r else None

    def locked(self, request_id: UUID) -> e.Request | None:
        r = m.Request.objects.select_for_update().filter(id=request_id).first()
        return _request(r) if r else None

    def latest(self, place: UUID, subject_type: str, subject_id: str, *, lock: bool = False) -> e.Request | None:
        rows = m.Request.objects.select_for_update() if lock else m.Request.objects
        r = rows.filter(container_id=place, subject_type=subject_type, subject_id=subject_id).order_by("-id").first()
        return _request(r) if r else None

    def page(self, place: UUID, status: str, subject_type: str, after: str | None, limit: int) -> list[e.Request]:
        rows = m.Request.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if subject_type:
            rows = rows.filter(subject_type=subject_type)
        return _page(rows, after, limit)

    def waiting_for(self, place: UUID, person: UUID, roles: list[str], after: str | None, limit: int
                    ) -> list[e.Request]:
        me = str(person)
        rows = m.Request.objects.filter(container_id=place, status=e.WAITING)
        rows = rows.filter(Q(step_people__contains=[me]) | Q(step_roles__has_any_keys=roles))
        return _page(rows.exclude(barred__contains=[me]), after, limit)

    def asked_by(self, place: UUID, person: UUID, after: str | None, limit: int) -> list[e.Request]:
        return _page(m.Request.objects.filter(container_id=place, asked_by=person), after, limit)

    def add(self, request: e.Request) -> bool:
        try:
            with transaction.atomic():
                m.Request.objects.create(**_values(request))
        except IntegrityError:
            return False
        return True

    def save(self, request: e.Request) -> None:
        m.Request.objects.filter(id=request.id).update(**{k: v for k, v in _values(request).items() if k != "id"})

    def of_person(self, person: UUID) -> list[e.Request]:
        return [_request(r) for r in m.Request.objects.filter(asked_by=person).order_by("id")]


class Decisions:
    def of_request(self, request_id: UUID) -> list[e.Decision]:
        return [_decision(r) for r in m.Decision.objects.filter(request_id=request_id).order_by("id")]

    def add(self, decision: e.Decision) -> None:
        m.Decision.objects.create(**{k: getattr(decision, k) for k in _D})

    def of_person(self, person: UUID) -> list[e.Decision]:
        return [_decision(r) for r in m.Decision.objects.filter(person_id=person).order_by("id")]

    def forget_notes(self, person: UUID) -> int:
        return (m.Decision.objects.filter(person_id=person).exclude(note="").update(note="")
                + m.Request.objects.filter(asked_by=person).exclude(note="").update(note=""))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.flows = Flows()
        self.requests = Requests()
        self.decisions = Decisions()
