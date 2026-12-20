"""Keeping records: a place's, and a person's own. ``own`` says which: the caller's own, wherever they are, or those
of the place they work in. A person's own are kept at the platform's root."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import RecordExpired, RecordExpiring
from .ports import as_uuid, now, reach, store, zone

FILE = "credentials.record"  # the storage purpose of the files
FILE_LIMITS = (15, ["image/*", "application/pdf"])
REMIND = "credentials.record.remind"
DETAILS = ("title", "issuer", "number", "starts_on", "expires_on", "file", "note", "keeper")
ALWAYS = {"note", "keeper"}  # these may change after it was shared or checked


def _home(ctx: Context, own: bool) -> UUID:
    if not own:
        return ctx.container.id
    root = containers.root()
    if root is None:
        raise Refused("no_such_place")
    return root.id


def get(ctx: Context, record_id: Any, *, own: bool, lock: bool = False) -> e.Record:
    records = store().records
    key = as_uuid(record_id, "no_such_credential")
    found = records.locked(key) if lock else records.get(key)
    mine = found is not None and found.own == own and (
        found.person_id == ctx.actor.id if own else found.container_id == ctx.container.id)
    if not mine:
        raise Refused("no_such_credential")
    return found


def listed(ctx: Context, after: str | None, limit: int, *, person: UUID | None = None, kind: UUID | None = None,
           until: Any = None) -> list[e.Record]:
    return store().records.kept_by(ctx.container.id, after, limit, person=person, kind=kind,
                                   until=rules.day(until, "until"))


def listed_own(ctx: Context, after: str | None, limit: int) -> list[e.Record]:
    return store().records.own_of(ctx.actor.id, after, limit)


def fixed(record_id: UUID) -> bool:
    """Whether somebody else has seen or checked it, so it must stay what it was."""
    return bool(store().shares.of(record_id) or store().checks.of([record_id]))


# -- files ----------------------------------------------------------------------------------------------------------
def upload(ctx: Context, name: str, content_type: str, size: int, *, own: bool
           ) -> tuple[dict[str, Any], dict[str, Any]]:
    with system_context(_home(ctx, own)) as there:
        return storage.start(there, name, content_type, size, purpose=FILE, person=ctx.actor.id, default=FILE_LIMITS)


def _attached(ctx: Context, home: UUID, file_id: Any) -> UUID:
    """A file the caller uploaded for this, and that no record has yet."""
    try:
        key = file_id if isinstance(file_id, UUID) else UUID(str(file_id))
    except ValueError:
        raise Rejected("file", "credential_file_unknown") from None
    with system_context(home) as there:
        found = storage.file(there, key)
        if found is None or found["purpose"] != FILE or found["created_by"] != ctx.actor.id or \
                store().records.uses_file(key):
            raise Rejected("file", "credential_file_unknown")
        if found["status"] != "ready":
            storage.finish(there, key)
    return key


def _drop_file(record: e.Record) -> None:
    if record.file_id is not None:
        with system_context(record.container_id) as there:
            if storage.file(there, record.file_id) is not None:
                storage.delete(there, record.file_id)


def file_of(record: e.Record) -> dict[str, Any] | None:
    """The record's file with a short-lived link. An edit that keeps the file gives its ``id`` back."""
    if record.file_id is None:
        return None
    with system_context(record.container_id) as there:
        found = storage.file(there, record.file_id)
        if found is None or found["status"] != "ready":
            return None
        return {"id": str(record.file_id), "name": found["name"], "content_type": found["content_type"],
                **storage.link(there, record.file_id)}


# -- keeping --------------------------------------------------------------------------------------------------------
def add(ctx: Context, given: dict[str, Any], *, own: bool, kind: Any = None, person: UUID | None = None) -> e.Record:
    """Keep one about the caller (``own``), about a member of the place (``person``), or about the place."""
    home = _home(ctx, own)
    if own:
        person = ctx.actor.id
    elif person is not None and not _belongs(ctx, person):
        raise Rejected("person", "credential_not_a_member")
    record = e.Record(id=new_id(), container_id=home, title="", person_id=person, own=own,
                      keeper_id=ctx.actor.id, created_by=ctx.actor.id, created_at=now())
    found = _kind(ctx, home, kind)
    if found is not None:
        if found.retired:
            raise Rejected("kind", "credential_kind_retired")
        record.kind_id = found.id
    _keep(ctx, record, found, given)
    store().records.add(record)
    _plan(record, found)
    return record


def replace(ctx: Context, record_id: Any, given: dict[str, Any], *, own: bool) -> e.Record:
    """A renewal, or a correction of one that is fixed: a new record of the same kind about the same holder."""
    old = get(ctx, record_id, own=own, lock=True)
    if store().records.replacement(old.id) is not None:
        raise Refused("credential_replaced")
    record = e.Record(id=new_id(), container_id=old.container_id, title=old.title, kind_id=old.kind_id,
                      person_id=old.person_id, own=own, issuer=old.issuer, keeper_id=old.keeper_id,
                      replaces_id=old.id, created_by=ctx.actor.id, created_at=now())
    kind = store().kinds.get(old.kind_id) if old.kind_id else None
    _keep(ctx, record, kind, given)
    store().records.add(record)
    _plan(record, kind)
    return record


def change(ctx: Context, record_id: Any, given: dict[str, Any], *, own: bool) -> e.Record:
    record = get(ctx, record_id, own=own, lock=True)
    if record.status != e.ACTIVE:
        raise Refused("credential_withdrawn")
    if set(given) - ALWAYS and fixed(record.id):
        raise Refused("credential_fixed")
    before = e.Record(**vars(record))
    kind = store().kinds.get(record.kind_id) if record.kind_id else None
    _keep(ctx, record, kind, given)
    store().records.save(record)
    if before.file_id != record.file_id:
        _drop_file(before)
    if before.expires_on != record.expires_on:
        _plan(record, kind)
    return record


def remove(ctx: Context, record_id: Any, *, own: bool) -> None:
    """Delete one nobody else has seen or checked."""
    record = get(ctx, record_id, own=own, lock=True)
    if fixed(record.id):
        raise Refused("credential_fixed")
    delete(record)


def delete(record: e.Record) -> None:
    store().records.remove(record.id)
    _drop_file(record)


def withdraw(ctx: Context, record_id: Any, reason: str, *, own: bool) -> e.Record:
    """It no longer counts, because its issuer took it back, say. It stays kept, for those who saw it."""
    record = get(ctx, record_id, own=own, lock=True)
    if record.status != e.ACTIVE:
        raise Refused("credential_withdrawn")
    record.status, record.reason = e.WITHDRAWN, rules.text(reason, "reason", 1000, required=True)
    store().records.save(record)
    return record


def _belongs(ctx: Context, person: UUID) -> bool:
    """A member of the place, or of one above it up to the edge of its organisation."""
    path = ctx.container.path
    return any(containers.is_member(person, p) for p in path[path.index(ctx.container.boundary):])


def _kind(ctx: Context, home: UUID, kind_id: Any) -> e.Kind | None:
    if kind_id in (None, ""):
        return None
    found = store().kinds.get(as_uuid(kind_id, "no_such_credential_kind"))
    # A person's own are kept at the root, so only the root's kinds fit them.
    if found is None or found.container_id not in ((home,) if home != ctx.container.id else reach(ctx)):
        raise Refused("no_such_credential_kind")
    return found


def _keep(ctx: Context, r: e.Record, kind: e.Kind | None, given: dict[str, Any]) -> None:
    for name, most in (("title", 200), ("issuer", 200), ("number", 100), ("note", 2000)):
        if name in given:
            setattr(r, name, rules.text(given[name], name, most))
    if kind is not None and not r.title:
        r.title = kind.title
    for name in ("starts_on", "expires_on"):
        if name in given:
            setattr(r, name, rules.day(given[name], name))
    if "keeper" in given and not r.own:
        keeper = as_uuid(given["keeper"], "no_such_person")
        if not _belongs(ctx, keeper):
            raise Rejected("keeper", "credential_not_a_member")
        r.keeper_id = keeper
    if "file" in given and given["file"] != r.file_id and str(given["file"] or "") != str(r.file_id or ""):
        r.file_id = _attached(ctx, r.container_id, given["file"]) if given["file"] else None
    rules.check_record(r, kind)


# -- reminders ------------------------------------------------------------------------------------------------------
def _plan(record: e.Record, kind: e.Kind | None) -> None:
    """Each reminder, at eight in the morning where the place is, and one on the day after the last. Those whose time
    has passed are left out. A job names the last day it was planned for, so a changed day leaves the old ones idle."""
    if record.expires_on is None:
        return
    with system_context(record.container_id) as there:
        here = zone(there)
    for days in [*(kind.remind_days if kind else e.REMIND_DAYS), -1]:
        at = datetime.combine(record.expires_on - timedelta(days=days), time(8), tzinfo=here)
        if at > now():
            on = record.expires_on.isoformat()
            jobs.schedule(REMIND, {"id": str(record.id), "expires_on": on, "expired": days < 0},
                          container=record.container_id, at=at, key=f"credentials:remind:{record.id}:{on}:{days}")


def remind(ctx: Context, record_id: UUID, expires_on: str, expired: bool) -> str:
    """Run by a job. Nothing is said about one that was changed, withdrawn, replaced or removed."""
    record = store().records.get(record_id)
    if record is None or record.status != e.ACTIVE or str(record.expires_on) != expires_on or \
            store().records.replacement(record.id) is not None:
        return "idle"
    made = RecordExpired if expired else RecordExpiring
    ctx.emit(made(record=record.id, container=record.container_id, person=record.person_id, kind=record.kind_id,
                  expires_on=record.expires_on))
    return "said"
