"""Credentials for a place's staff (``manage``): kinds, the place's records, and those shared with it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import kinds, records, sharing
from ..application.ports import refusals, store, today
from ..domain import rules
from . import shapes
from .inputs import One, RecordChanges, RecordDetails, ShareWith, Upload, WithReason, changed, given

MANAGE = ["manage"]
READ, WRITE, CHECK, CONFIGURE = ("credentials.read", "credentials.manage", "credentials.check",
                                 "credentials.configure")
PERMISSIONS = [READ, WRITE, CHECK, CONFIGURE]


# -- kinds ----------------------------------------------------------------------------------------------------------
@dataclass
class KindFilter:
    retired: bool = False  # also those no longer used


@query("credentials.kind.list", permission=READ, audiences=MANAGE)
def kind_list(ctx: Context, data: KindFilter) -> dict[str, Any]:
    """Kinds kept here and in the places above."""
    return {"items": [shapes.kind(k) for k in kinds.listed(ctx, retired=data.retired)]}


@dataclass
class CreateKind:
    title: str
    about: str = "any"  # place, person or any
    guide: str = ""
    needs_expiry: bool = True
    needs_number: bool = False
    needs_file: bool = False
    remind_days: list[int] = field(default_factory=lambda: [60, 30, 7])


@command("credentials.kind.create", permission=CONFIGURE, audiences=MANAGE)
def kind_create(ctx: Context, data: CreateKind) -> dict[str, Any]:
    """A kind this place and those inside it can use."""
    with refusals():
        return shapes.kind(kinds.create(ctx, vars(data)))


@dataclass
class UpdateKind:
    id: UUID
    title: str | None = None
    about: str | None = None
    guide: str | None = None
    needs_expiry: bool | None = None
    needs_number: bool | None = None
    needs_file: bool | None = None
    remind_days: list[int] | None = None
    retired: bool | None = None


@command("credentials.kind.update", permission=CONFIGURE, audiences=MANAGE)
def kind_update(ctx: Context, data: UpdateKind) -> dict[str, Any]:
    """Change a kind kept here, or retire it. Records kept before stay as they are."""
    with refusals():
        return shapes.kind(kinds.change(ctx, data.id, changed(data)))


# -- the place's records --------------------------------------------------------------------------------------------
@dataclass
class RecordFilter(Page):
    person: UUID | None = None
    kind: UUID | None = None
    until: str = ""  # those that expire on or before this day


@query("credentials.record.list", permission=READ, audiences=MANAGE)
def record_list(ctx: Context, data: RecordFilter) -> dict[str, Any]:
    on = today(ctx)
    with refusals():
        out = page_of(ctx, lambda after, limit: records.listed(ctx, after, limit, person=data.person, kind=data.kind,
                                                               until=data.until), data, lambda r: r)
    people = shapes.names(r.person_id for r in out["items"])
    return {**out, "items": [{**shapes.record(r, on), "person_name": people.get(r.person_id, "")}
                             for r in out["items"]]}


@query("credentials.record.show", permission=READ, audiences=MANAGE)
def record_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.kept(ctx, records.get(ctx, data.id, own=False))


@command("credentials.file.start", permission=WRITE, audiences=MANAGE)
def file_start(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a scan. Send the bytes to ``upload``, then name the file on the record."""
    with refusals():
        file, upload = records.upload(ctx, data.name, data.content_type, data.size, own=False)
    return {"file": file, "upload": upload}


@dataclass
class AddRecord(RecordDetails):
    kind: UUID | None = None  # none for something known only by its title
    person: UUID | None = None  # a member it is about; none for the place itself
    keeper: UUID | None = None  # who is reminded; the caller unless said


@command("credentials.record.add", permission=WRITE, audiences=MANAGE)
def record_add(ctx: Context, data: AddRecord) -> dict[str, Any]:
    with refusals():
        details = {**given(data), **({"keeper": data.keeper} if data.keeper else {})}
        return shapes.kept(ctx, records.add(ctx, details, own=False, kind=data.kind, person=data.person))


@dataclass
class UpdateRecord(RecordChanges):
    keeper: UUID | None = None


@command("credentials.record.update", permission=WRITE, audiences=MANAGE)
def record_update(ctx: Context, data: UpdateRecord) -> dict[str, Any]:
    """Once it was shared or checked, only the note and who looks after it change."""
    with refusals():
        return shapes.kept(ctx, records.change(ctx, data.id, changed(data), own=False))


@command("credentials.record.replace", permission=WRITE, audiences=MANAGE)
def record_replace(ctx: Context, data: RecordChanges) -> dict[str, Any]:
    """Record a renewal. Title and issuer stay the same unless given."""
    with refusals():
        return shapes.kept(ctx, records.replace(ctx, data.id, changed(data), own=False))


@command("credentials.record.remove", permission=WRITE, audiences=MANAGE)
def record_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete one that was never shared or checked."""
    with refusals():
        records.remove(ctx, data.id, own=False)
    return {"removed": True}


@command("credentials.record.withdraw", permission=WRITE, audiences=MANAGE)
def record_withdraw(ctx: Context, data: WithReason) -> dict[str, Any]:
    with refusals():
        return shapes.kept(ctx, records.withdraw(ctx, data.id, data.reason, own=False))


@command("credentials.record.share", permission=WRITE, audiences=MANAGE)
def record_share(ctx: Context, data: ShareWith) -> dict[str, Any]:
    """Let another place see and check it. From then on it is fixed."""
    with refusals():
        sharing.share(ctx, data.id, data.to, own=False)
        return shapes.kept(ctx, records.get(ctx, data.id, own=False))


@command("credentials.record.unshare", permission=WRITE, audiences=MANAGE)
def record_unshare(ctx: Context, data: ShareWith) -> dict[str, Any]:
    with refusals():
        sharing.unshare(ctx, data.id, data.to, own=False)
        return shapes.kept(ctx, records.get(ctx, data.id, own=False))


@dataclass
class Needs:
    kinds: list[UUID]
    on: str = ""  # the day; today unless said
    person: UUID | None = None  # a member; none for the place itself


@query("credentials.standing.show", permission=READ, audiences=MANAGE)
def standing_show(ctx: Context, data: Needs) -> dict[str, Any]:
    """Which of these kinds are held on a day."""
    with refusals():
        rows = sharing.held(ctx, data.kinds, rules.day(data.on, "on"), person=data.person)
    return {"items": shapes.standing(rows)}


# -- what others shared ---------------------------------------------------------------------------------------------
@query("credentials.shared.list", permission=CHECK, audiences=MANAGE)
def shared_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Records their holders shared with this place. Those given for a bid, say, are seen there."""
    on = today(ctx)
    out = page_of(ctx, lambda after, limit: sharing.shared_with(ctx, after, limit), data, lambda s: s)
    found = {r.id: r for r in store().records.many([s.record_id for s in out["items"]])}
    people = shapes.names(r.person_id for r in found.values())
    return {**out, "items": [{**shapes.record(r, on), "person_name": people.get(r.person_id, "")}
                             for r in (found[s.record_id] for s in out["items"])]}


@query("credentials.shared.show", permission=CHECK, audiences=MANAGE)
def shared_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.seen(ctx, sharing.seen(ctx, data.id))


@dataclass
class Finding:
    id: UUID
    passed: bool
    note: str = ""  # the holder reads it; needed when it did not pass


@command("credentials.check.add", permission=CHECK, audiences=MANAGE)
def check_add(ctx: Context, data: Finding) -> dict[str, Any]:
    """Say whether a record is good: one shared with this place, or one it keeps about a member that somebody else
    recorded. A later check takes the place of an earlier one."""
    with refusals():
        return shapes.check(sharing.check(ctx, data.id, data.passed, data.note)) or {}


OPERATIONS = [kind_list, kind_create, kind_update, record_list, record_show, file_start, record_add, record_update,
              record_replace, record_remove, record_withdraw, record_share, record_unshare, standing_show, shared_list,
              shared_show, check_add]
