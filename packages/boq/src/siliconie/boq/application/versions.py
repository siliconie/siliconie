"""Freezing a bill into versions others can rely on."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from . import bills
from .events import VersionFrozen
from .ports import as_uuid, now, store


def get(ctx: Context | None, version_id: Any) -> e.Version:
    """A version; of the place in ``ctx``, or any with None (for a package that decided who may see it)."""
    found = store().versions.get(as_uuid(version_id, "no_such_bill_version"))
    if found is None or (ctx is not None and found.container_id != ctx.container.id):
        raise Refused("no_such_bill_version")
    return found


def latest(bill: e.Bill) -> e.Version:
    found = store().versions.latest(bill.id)
    if found is None:
        raise Refused("boq_not_frozen")
    return found


def freeze(ctx: Context, bill_id: Any, note: str = "") -> e.Version:
    s = store()
    bill = bills.get(ctx, bill_id, lock=True)
    if bill.status == e.ARCHIVED:
        raise Refused("boq_archived")
    rows = bills.lines(bill)
    rules.may_freeze(rows)
    bill.versions += 1
    version = e.Version(id=new_id(), bill_id=bill.id, container_id=bill.container_id, number=bill.versions,
                        currency=bill.currency, total=rules.total(rows), lines=rows,
                        note=rules.text(note, "note", 1000), show_workings=bill.show_workings,
                        created_by=ctx.actor.id, created_at=now())
    s.versions.add(version)
    s.bills.save(bill)
    ctx.emit(VersionFrozen(version=version.id, bill=bill.id, container=bill.container_id, number=version.number))
    return version


def listed(ctx: Context, bill_id: Any, after: str | None, limit: int) -> list[e.Version]:
    return store().versions.page(bills.get(ctx, bill_id).id, after, limit)


def changes(ctx: Context, old_id: Any, new_version: Any) -> list[dict[str, Any]]:
    old, new = get(ctx, old_id), get(ctx, new_version)
    if old.bill_id != new.bill_id:
        raise Refused("no_such_bill_version")
    return rules.changes(old, new)
