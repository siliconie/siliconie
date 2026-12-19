"""A person's own credentials (``member``), the same wherever they are. No staff see them unless they are shared."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from siliconie.container.interface import api as containers

from ..application import records, sharing
from ..application.ports import refusals, store, today
from ..domain import entities as e
from . import shapes
from .inputs import One, RecordChanges, RecordDetails, ShareWith, Upload, WithReason, changed, given

MEMBER = ["member"]
MINE = "credentials.mine"
PERMISSIONS = [MINE]


def _show(ctx: Context, record_id: UUID) -> dict[str, Any]:
    return shapes.kept(ctx, records.get(ctx, record_id, own=True))


@dataclass
class Nothing:
    pass


@query("credentials.mine.kinds", permission=MINE, audiences=MEMBER)
def mine_kinds(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The platform's kinds that a person can hold."""
    root = containers.root()
    found = store().kinds.of([root.id]) if root else []
    return {"items": [shapes.kind(k) for k in found if not k.retired and k.about != e.PLACE]}


@query("credentials.mine.list", permission=MINE, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    on = today(ctx)
    return page_of(ctx, lambda after, limit: records.listed_own(ctx, after, limit), data,
                   lambda r: shapes.record(r, on))


@query("credentials.mine.show", permission=MINE, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return _show(ctx, data.id)


@command("credentials.mine.upload", permission=MINE, audiences=MEMBER)
def mine_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a scan. Send the bytes to ``upload``, then name the file on the record."""
    with refusals():
        file, upload = records.upload(ctx, data.name, data.content_type, data.size, own=True)
    return {"file": file, "upload": upload}


@dataclass
class AddMine(RecordDetails):
    kind: UUID | None = None


@command("credentials.mine.add", permission=MINE, audiences=MEMBER)
def mine_add(ctx: Context, data: AddMine) -> dict[str, Any]:
    with refusals():
        return shapes.kept(ctx, records.add(ctx, given(data), own=True, kind=data.kind))


@command("credentials.mine.update", permission=MINE, audiences=MEMBER)
def mine_update(ctx: Context, data: RecordChanges) -> dict[str, Any]:
    """Once it was shared or checked, only the note changes."""
    with refusals():
        return shapes.kept(ctx, records.change(ctx, data.id, changed(data), own=True))


@command("credentials.mine.replace", permission=MINE, audiences=MEMBER)
def mine_replace(ctx: Context, data: RecordChanges) -> dict[str, Any]:
    """Record a renewal."""
    with refusals():
        return shapes.kept(ctx, records.replace(ctx, data.id, changed(data), own=True))


@command("credentials.mine.remove", permission=MINE, audiences=MEMBER)
def mine_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete one that was never shared or checked."""
    with refusals():
        records.remove(ctx, data.id, own=True)
    return {"removed": True}


@command("credentials.mine.withdraw", permission=MINE, audiences=MEMBER)
def mine_withdraw(ctx: Context, data: WithReason) -> dict[str, Any]:
    with refusals():
        return shapes.kept(ctx, records.withdraw(ctx, data.id, data.reason, own=True))


@command("credentials.mine.share", permission=MINE, audiences=MEMBER)
def mine_share(ctx: Context, data: ShareWith) -> dict[str, Any]:
    """Let a place see and check it. From then on it is fixed."""
    with refusals():
        sharing.share(ctx, data.id, data.to, own=True)
        return _show(ctx, data.id)


@command("credentials.mine.unshare", permission=MINE, audiences=MEMBER)
def mine_unshare(ctx: Context, data: ShareWith) -> dict[str, Any]:
    with refusals():
        sharing.unshare(ctx, data.id, data.to, own=True)
        return _show(ctx, data.id)


OPERATIONS = [mine_kinds, mine_list, mine_show, mine_upload, mine_add, mine_update, mine_replace, mine_remove,
              mine_withdraw, mine_share, mine_unshare]
