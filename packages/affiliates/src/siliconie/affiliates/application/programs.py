"""A place's affiliate program."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from .ports import now, require_entitled, store

FIELDS = ("percent", "window_days", "hold_days", "open", "terms", "active", "on_fees", "earn_days", "to_wallet")


def _platform() -> UUID | None:
    from siliconie.container.interface import api as containers

    found = containers.root()
    return found.id if found is not None else None


def of(place: UUID) -> e.Program | None:
    return store().programs.of(place)


def put(ctx: Context, given: dict[str, Any]) -> e.Program:
    """Start the place's program or change it. A new rate counts for commissions earned from now on."""
    require_entitled(ctx)
    s = store()
    found = s.programs.of(ctx.container.id)
    item = found or e.Program(id=new_id(), container_id=ctx.container.id, created_at=now())
    if "percent" in given:
        item.percent = rules.percent(given["percent"])
    if "window_days" in given:
        item.window_days = rules.days(given["window_days"], "window_days", 1, 365)
    if "hold_days" in given:
        item.hold_days = rules.days(given["hold_days"], "hold_days", 0, 120)
    if "open" in given:
        item.open = bool(given["open"])
    if "active" in given:
        item.active = bool(given["active"])
    if "terms" in given:
        item.terms = str(given["terms"] or "").strip()[:4000]
    if "on_fees" in given:
        if given["on_fees"] and ctx.container.id != _platform():
            raise Rejected("on_fees", "fees_only_at_root")
        item.on_fees = bool(given["on_fees"])
    if "earn_days" in given:
        item.earn_days = rules.days(given["earn_days"], "earn_days", 1, 1825)
    if "to_wallet" in given:
        item.to_wallet = bool(given["to_wallet"])
    item.updated_at = now()
    if found:
        s.programs.save(item)
    else:
        s.programs.add(item)
    return item
