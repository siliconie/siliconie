"""Reports, for the people who decide them: a target's own moderators (as its owner says, such as its author or the
place's managers) for that target, and the platform's moderators for every target."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, NotFound

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import is_moderator, now, owner_of, refusals, store


def _may_decide(ctx: Context, report: e.Report) -> bool:
    if is_moderator(ctx):
        return True
    try:
        owner = owner_of(report.target_type)
    except NotFound:
        return False
    return bool(owner.can_moderate(ctx, report.target_id))


def get(ctx: Context, report_id: UUID) -> e.Report:
    """A report its reporter or one of its moderators may see."""
    found = store().reports.get(report_id)
    if found is None or not (found.reporter_id == ctx.actor.id or _may_decide(ctx, found)):
        raise NotFound(code="report_not_found")
    return found


def of_target(ctx: Context, target_type: Any, target_id: Any, status: str, before: str | None,
              limit: int) -> list[e.Report]:
    """A target's reports, for its moderators."""
    with refusals():
        target = e.Target(rules.target_type(target_type), rules.target_id(target_id))
    owner = owner_of(target.type)
    if not (is_moderator(ctx) or owner.can_moderate(ctx, target.id)):
        raise Forbidden(code="not_a_moderator")
    return store().reports.page(before, limit, target=target, status=status)


def to_decide(ctx: Context, place: UUID, status: str, before: str | None, limit: int) -> list[e.Report]:
    """The reports in a place that the person in ``ctx`` may decide, newest first: those on targets they moderate
    (such as messages in conversations they run), or all of them for the platform's moderators."""
    if is_moderator(ctx):
        return store().reports.page(before, limit, container=place, status=status)
    found: list[e.Report] = []
    cursor = before
    # Reports are few next to what they are about, so reading a few pages to fill one is cheap.
    for _ in range(10):
        rows = store().reports.page(cursor, limit * 2, container=place, status=status)
        found += [r for r in rows if _may_decide(ctx, r)]
        if len(found) >= limit or len(rows) < limit * 2:
            break
        cursor = str(rows[-1].id)
    return found[:limit]


def about(ctx: Context, report: e.Report) -> dict[str, Any]:
    """What the report is about, as its target's package says, for the people deciding it."""
    try:
        return owner_of(report.target_type).about(ctx, report.target_id) or {}
    except NotFound:
        return {}


def everywhere(status: str, place: UUID | None, before: str | None, limit: int) -> list[e.Report]:
    """Every report, for the platform's moderators."""
    return store().reports.page(before, limit, container=place, status=status)


def mine(ctx: Context, before: str | None, limit: int) -> list[e.Report]:
    return store().reports.page(before, limit, reporter=ctx.actor.id)


def decide(ctx: Context, report_id: UUID, status: Any, note: Any = "") -> e.Report:
    """Move a report on: to ``under_review``, or close it as ``resolved`` (something was done) or ``dismissed``. The
    note is shown to the reporter. Taking the target down is its own package's business, not engagement's."""
    s = store()
    found = s.reports.get(report_id)
    if found is None or not _may_decide(ctx, found):
        raise NotFound(code="report_not_found")
    with refusals():
        to = rules.decide(found, status)
        said = rules.text(note, "note", e.NOTE_MAX)
    target = e.Target(found.target_type, found.target_id)
    counter = s.counters.locked(target, found.container_id)
    found.status, found.decided_by, found.decided_at = to, ctx.actor.id, now()
    if said:
        found.note = said
    s.reports.save(found)
    if to in e.CLOSED:
        rules.count(counter, "reports_open", -1)
        counter.updated_at = now()
        s.counters.save(counter)
    ctx.changed("status")
    ctx.emit(ev.ReportDecided(report=found.id, target_type=found.target_type, target_id=found.target_id,
                              container=found.container_id, reporter=found.reporter_id, status=to,
                              decided_by=ctx.actor.id, note=said))
    return found
