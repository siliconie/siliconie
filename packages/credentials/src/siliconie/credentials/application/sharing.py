"""Letting another place see a record, checking one, and asking which kinds are held on a day."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.container.interface import api as containers

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import kinds, records
from .events import RecordChecked
from .ports import as_uuid, now, reach, store, today


# -- the holder -----------------------------------------------------------------------------------------------------
def share(ctx: Context, record_id: Any, to: Any, *, own: bool, owner: str = "", subject_id: str = "") -> e.Share:
    """Let a place see it. Sharing it again answers the share there is."""
    record = records.get(ctx, record_id, own=own, lock=True)
    if record.status != e.ACTIVE:
        raise Refused("credential_withdrawn")
    place = containers.container_of(as_uuid(to, "no_such_place"))
    if place is None or not place.active:
        raise Refused("no_such_place")
    if place.id == record.container_id and not own:
        raise Rejected("to", "credential_kept_there")
    found = store().shares.live(record.id, place.id, owner, subject_id)
    if found is None:
        found = e.Share(id=new_id(), record_id=record.id, container_id=place.id,
                        owner=rules.text(owner, "owner", 100), subject_id=rules.text(subject_id, "subject_id", 100),
                        created_by=ctx.actor.id, created_at=now())
        store().shares.add(found)
    return found


def unshare(ctx: Context, record_id: Any, to: Any, *, own: bool) -> None:
    """End a share the holder made directly. One given for something, such as a bid, ends with it."""
    record = records.get(ctx, record_id, own=own, lock=True)
    found = store().shares.live(record.id, as_uuid(to, "no_such_credential_share"))
    if found is None:
        raise Refused("no_such_credential_share")
    _end(found)


def _end(found: e.Share) -> None:
    found.ended_at = now()
    store().shares.save(found)


def end_given(place: UUID, owner: str, subject_id: str) -> int:
    found = store().shares.given(place, owner, subject_id)
    for s in found:
        _end(s)
    return len(found)


# -- the other place ------------------------------------------------------------------------------------------------
def shared_with(ctx: Context, after: str | None, limit: int) -> list[e.Share]:
    return store().shares.page(ctx.container.id, after, limit)


def seen(ctx: Context, record_id: Any, *, owner: str = "", subject_id: str = "", lock: bool = False) -> e.Record:
    """A record this place was let see, directly or for one thing."""
    key = as_uuid(record_id, "no_such_credential")
    found = store().records.locked(key) if lock else store().records.get(key)
    if found is None or store().shares.live(key, ctx.container.id, owner, subject_id) is None:
        raise Refused("no_such_credential")
    return found


def given(ctx: Context, owner: str, subject_id: str) -> list[e.Record]:
    return store().records.many([s.record_id for s in store().shares.given(ctx.container.id, owner, subject_id)])


def check(ctx: Context, record_id: Any, passed: bool, note: str, *, owner: str = "", subject_id: str = "") -> e.Check:
    """Say whether a record is good, for this place and those inside it. A finding against it says why."""
    record = store().records.locked(as_uuid(record_id, "no_such_credential"))
    if record is None or record.own or record.container_id != ctx.container.id or owner:
        record = seen(ctx, record_id, owner=owner, subject_id=subject_id)
    rules.may_check(record, ctx.container.id, ctx.actor.id,
                    works_there=not record.own and containers.is_member(ctx.actor.id, record.container_id))
    found = e.Check(id=new_id(), record_id=record.id, container_id=ctx.container.id, person_id=ctx.actor.id,
                    passed=passed, note=rules.text(note, "note", 1000, required=not passed), at=now())
    store().checks.add(found)
    ctx.emit(RecordChecked(record=record.id, container=ctx.container.id, passed=passed))
    return found


# -- what is held ---------------------------------------------------------------------------------------------------
def held(ctx: Context, needed: Iterable[Any], on: date | None, *, own: bool = False, person: UUID | None = None
         ) -> list[dict[str, Any]]:
    """Which of the needed kinds the place holds on a day, or a member of it (``person``), or the caller (``own``)."""
    wanted = [kinds.get(ctx, k) for k in needed]
    who = ctx.actor.id if own else person
    return _standing(ctx, wanted, store().records.held(None if own else ctx.container.id, who,
                                                       [k.id for k in wanted]), on)


def held_by(ctx: Context, needed: Iterable[Any], on: date | None, owner: str, subject_id: str) -> list[dict[str, Any]]:
    """Which of the needed kinds are among the records given for one thing."""
    return _standing(ctx, [kinds.get(ctx, k) for k in needed], given(ctx, owner, subject_id), on)


def _standing(ctx: Context, wanted: list[e.Kind], found: list[e.Record], on: date | None) -> list[dict[str, Any]]:
    return rules.standing(wanted, found, store().checks.of([r.id for r in found]), reach(ctx),
                          on or today(ctx))
