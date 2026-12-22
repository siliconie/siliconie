"""What other packages may use of credentials, inside their own operations. Errors are the kernel's.

    from siliconie.credentials.interface import api as credentials

    # The bidder, in their own place: what is still missing, then hand records over with the bid.
    credentials.held(ctx, tender.needs, on=tender.closes_on)
    credentials.give(ctx, record_ids, to=tender.container_id, owner="tender.bid", subject_id=bid.id)

    # The buyer, in theirs, once bids are opened.
    credentials.held_by(ctx, tender.needs, "tender.bid", bid.id, on=tender.closes_on)
    credentials.given(ctx, "tender.bid", bid.id)
    credentials.check(ctx, record_id, True, owner="tender.bid", subject_id=bid.id)

    # A course a member finished.
    credentials.issue(ctx, person, {"title": "Cash handling", "issuer": "Head office", "expires_on": day})

Kinds are matched by id, so needs asked of people outside the place must be the platform's kinds. Nobody sees a record
given for something except through the package it was given to. Check who may do what before calling: credentials only
makes sure that people hand over records they keep, and that nobody checks their own."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import kinds as _kinds
from ..application import records, sharing
from ..application.ports import refusals
from . import shapes


def kinds(ctx: Context) -> list[dict[str, Any]]:
    """Those usable in ``ctx.container``."""
    return [shapes.kind(k) for k in _kinds.listed(ctx)]


def held(ctx: Context, needed: Iterable[Any], on: date | None = None, *, person: UUID | None = None,
         own: bool = False) -> list[dict[str, Any]]:
    """For each needed kind: ``{"kind", "title", "state", "record", "expires_on", "passed"}``, for the place, a member
    it keeps records about (``person``), or the caller's own (``own``). ``state`` is valid, not_started, expired or
    missing."""
    with refusals():
        return shapes.standing(sharing.held(ctx, needed, on, own=own, person=person))


def give(ctx: Context, records: Iterable[Any], *, to: UUID, owner: str, subject_id: Any, own: bool = False) -> None:
    """Let ``to`` see records of the caller's place, or the caller's own, for one thing of your package's."""
    if not owner:
        raise ValueError("say which type the records are given for")
    with refusals():
        for r in records:
            sharing.share(ctx, r, to, own=own, owner=owner, subject_id=str(subject_id))


def take_back(to: UUID, owner: str, subject_id: Any) -> int:
    """End what was given for one thing, as when a bid is withdrawn. How many records."""
    return sharing.end_given(to, owner, str(subject_id))


def given(ctx: Context, owner: str, subject_id: Any) -> list[dict[str, Any]]:
    """What this place was given for one thing, each with a short-lived link to its file."""
    return [shapes.seen(ctx, r) for r in sharing.given(ctx, owner, str(subject_id))]


def held_by(ctx: Context, needed: Iterable[Any], owner: str, subject_id: Any, on: date | None = None
            ) -> list[dict[str, Any]]:
    """As ``held``, among the records this place was given for one thing."""
    with refusals():
        return shapes.standing(sharing.held_by(ctx, needed, on, owner, str(subject_id)))


def check(ctx: Context, record_id: Any, passed: bool, note: str = "", *, owner: str, subject_id: Any) -> None:
    """The caller's finding about a record given for one thing. It counts in this place and those inside it."""
    with refusals():
        sharing.check(ctx, record_id, passed, note, owner=owner, subject_id=str(subject_id))


def issue(ctx: Context, person: UUID, given: dict[str, Any], *, kind: Any = None) -> UUID:
    """Keep a credential about a member of the place, as when they finish a course: ``given`` has title, issuer,
    number, starts_on and expires_on. The record's id. Check first that the caller may: credentials does not."""
    with refusals():
        return records.add(ctx, given, own=False, kind=kind, person=person).id
