"""How credentials' records are shown. ``kept`` is for the holder; ``seen`` is for a place it was shared with, without
the holder's note, who looks after it, and what other places found."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity

from ..application import records
from ..application.ports import reach, store, today
from ..domain import entities as e
from ..domain import rules


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def kind(k: e.Kind) -> dict[str, Any]:
    return {"id": k.id, "title": k.title, "about": k.about, "guide": k.guide, "needs_expiry": k.needs_expiry,
            "needs_number": k.needs_number, "needs_file": k.needs_file, "remind_days": k.remind_days,
            "retired": k.retired, "place": k.container_id}


def record(r: e.Record, on: date) -> dict[str, Any]:
    """Without names or files: for lists."""
    return {"id": r.id, "kind": r.kind_id, "title": r.title, "person": r.person_id, "issuer": r.issuer,
            "number": r.number, "starts_on": r.starts_on, "expires_on": r.expires_on, "state": r.state(on),
            "has_file": r.file_id is not None, "reason": r.reason, "replaces": r.replaces_id}


def check(c: e.Check | None) -> dict[str, Any] | None:
    return None if c is None else {"place": c.container_id, "passed": c.passed, "note": c.note, "at": c.at}


def _named(r: e.Record, people: dict[UUID, str]) -> dict[str, Any] | None:
    return {"id": r.person_id, "name": people.get(r.person_id, "")} if r.person_id else None


def kept(ctx: Context, r: e.Record) -> dict[str, Any]:
    shares, checks = store().shares.of(r.id), rules.latest_by_place(store().checks.of([r.id]))
    people = names([r.person_id, r.keeper_id])
    places = containers.names([x.container_id for x in (*shares, *checks)])
    after = store().records.replacement(r.id)
    return {**record(r, today(ctx)), "person": _named(r, people), "note": r.note,
            "keeper": {"id": r.keeper_id, "name": people.get(r.keeper_id, "")} if r.keeper_id else None,
            "file": records.file_of(r), "replaced_by": after.id if after else None, "created_at": r.created_at,
            "fixed": bool(shares or checks),
            "shares": [{"place": s.container_id, "place_name": places.get(s.container_id, ""), "for": s.owner or None,
                        "created_at": s.created_at, "ended_at": s.ended_at} for s in shares],
            "checks": [{**(check(c) or {}), "place_name": places.get(c.container_id, "")} for c in checks]}


def seen(ctx: Context, r: e.Record) -> dict[str, Any]:
    found = rules.finding(store().checks.of([r.id]), r.id, reach(ctx))
    after = store().records.replacement(r.id)
    return {**record(r, today(ctx)), "person": _named(r, names([r.person_id])), "file": records.file_of(r),
            "holder": None if r.own else {"id": r.container_id, "name": containers.names([r.container_id]).get(
                r.container_id, "")}, "replaced": after is not None, "check": check(found)}


def standing(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``state`` is valid, not_started, expired or missing; ``passed`` is what the place's check said, if any."""
    return [{"kind": x["kind"].id, "title": x["kind"].title, "state": x["state"],
             "record": x["record"].id if x["record"] else None,
             "expires_on": x["record"].expires_on if x["record"] else None,
             "passed": x["check"].passed if x["check"] else None} for x in rows]
