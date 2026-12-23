"""Passes in a place (``manage``): issue and revoke them, see who was let in; and at the door, check codes."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import passes
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, CHECK = "passes.read", "passes.manage", "passes.check"
PERMISSIONS = [READ, WRITE, CHECK]


@dataclass
class Listing(Page):
    subject_kind: str = ""
    subject_id: UUID | None = None
    person: UUID | None = None
    status: str = ""


@query("passes.pass.list", permission=READ, audiences=MANAGE)
def pass_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's passes, newest first: for one thing, one holder or one status."""
    with refusals():
        if data.status and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_pass_status")
    out = page_of(ctx, lambda after, limit: store().passes.page(
        ctx.container.id, after, limit, subject_kind=data.subject_kind, subject_id=data.subject_id,
        person=data.person, statuses=[data.status] if data.status else []), data, lambda p: p)
    return {**out, "items": shapes.passes(out["items"])}


@dataclass
class One:
    id: UUID


@query("passes.pass.show", permission=READ, audiences=MANAGE)
def pass_show(ctx: Context, data: One) -> dict[str, Any]:
    """A pass, with every time it was shown at a door."""
    with refusals():
        p = passes.get(ctx, data.id)
    return {**shapes.one(p), "scans": shapes.scans(store().scans.page(ctx.container.id, None, 100, pass_id=p.id))}


@dataclass
class Issue:
    label: str = ""
    person: UUID | None = None  # the holder, when they have an account
    holder_name: str = ""  # otherwise, the name to print
    gates: list[str] = field(default_factory=list)  # the doors it opens; none means any
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    uses_allowed: int = 1  # more for a season pass or a 10-visit card


@command("passes.pass.issue", permission=WRITE, audiences=MANAGE)
def pass_issue(ctx: Context, data: Issue) -> dict[str, Any]:
    """Issue a pass by hand: a guest list, a staff badge, a visitor."""
    with refusals():
        return shapes.one(passes.issue(ctx, **vars(data)))


@dataclass
class Revoke:
    id: UUID
    reason: str


@command("passes.pass.revoke", permission=WRITE, audiences=MANAGE)
def pass_revoke(ctx: Context, data: Revoke) -> dict[str, Any]:
    """Stop a pass opening any door, saying why. The door shows the reason."""
    with refusals():
        return shapes.one(passes.revoke(ctx, data.id, data.reason))


@command("passes.pass.restore", permission=WRITE, audiences=MANAGE)
def pass_restore(ctx: Context, data: One) -> dict[str, Any]:
    """Undo a revoke."""
    with refusals():
        return shapes.one(passes.restore(ctx, data.id))


@dataclass
class Check:
    code: str
    gate: str = ""  # which door, when the place has several
    admit: bool = True  # false only looks, letting nobody in


def _verdict(outcome: str, p: e.Pass | None, scan: e.Scan | None) -> dict[str, Any]:
    out: dict[str, Any] = {"outcome": outcome, "admitted": outcome == e.ADMITTED, "scan": scan.id if scan else None}
    if p is not None:
        out["pass"] = shapes.one(p, code=False)
        out["uses_left"] = max(0, p.uses_allowed - p.uses)
    return out


@command("passes.pass.check", permission=CHECK, audiences=MANAGE)
def pass_check(ctx: Context, data: Check) -> dict[str, Any]:
    """At the door: what a code (typed or scanned from its QR) opens, and letting its holder in. The answer names
    the holder, to compare with who stands there, and why not when it doesn't open."""
    with refusals():
        return _verdict(*passes.check(ctx, data.code, data.gate, admit=data.admit))


@dataclass
class Undo:
    scan: UUID


@command("passes.pass.undo", permission=CHECK, audiences=MANAGE)
def pass_undo(ctx: Context, data: Undo) -> dict[str, Any]:
    """Take back an admission scanned by mistake: the pass gets its use back."""
    with refusals():
        return shapes.one(passes.undo(ctx, data.scan), code=False)


@dataclass
class Scans(Page):
    gate: str = ""


@query("passes.scan.list", permission=READ, audiences=MANAGE)
def scan_list(ctx: Context, data: Scans) -> dict[str, Any]:
    """Every scan here, newest first, let in or not: a door's log."""
    out = page_of(ctx, lambda after, limit: store().scans.page(ctx.container.id, after, limit, gate=data.gate),
                  data, lambda s: s)
    return {**out, "items": shapes.scans(out["items"])}


OPERATIONS = [pass_list, pass_show, pass_issue, pass_revoke, pass_restore, pass_check, pass_undo, scan_list]
