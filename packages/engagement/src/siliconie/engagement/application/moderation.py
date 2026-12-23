"""Reports, for the people who decide them: a target's own moderators (as its owner says, such as its author or the
place's managers) for that target, and the platform's moderators for every target."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, NotFound

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import events as ev
from .ports import Seen, is_moderator, now, owner_of, refusals, require_moderator, store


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


# -- ratings --------------------------------------------------------------------------------------------------------
def _rating(ctx: Context, rating_id: Any) -> tuple[e.Rating, Seen]:
    """A rating on a target the person in ``ctx`` moderates."""
    try:
        found = store().ratings.get(UUID(str(rating_id)))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="no_such_rating")
    seen = Seen(ctx, found.target_type, found.target_id)
    require_moderator(ctx, seen)
    return found, seen


def reply(ctx: Context, rating_id: Any, words: Any) -> e.Rating:
    """Answer a rating for the target, such as a shop thanking a buyer; empty takes the reply away."""
    r, seen = _rating(ctx, rating_id)
    if r.person_id == ctx.actor.id:
        raise Forbidden(code="reply_to_own_rating")
    with refusals():
        r.reply = rules.text(words, "reply", e.REVIEW_MAX)
    r.replied_by, r.replied_at = (ctx.actor.id, now()) if r.reply else (None, None)
    store().ratings.save(r)
    if r.reply:
        ctx.emit(ev.RatingReplied(target_type=r.target_type, target_id=r.target_id, container=seen.place,
                                  person=r.person_id, by=ctx.actor.id))
    ctx.changed("rating")
    return r


def hide(ctx: Context, rating_id: Any, hidden: bool, reason: Any) -> e.Rating:
    """Hide an unfair rating, with a reason, or show it again. A hidden rating is not shown or counted."""
    r, seen = _rating(ctx, rating_id)
    with refusals():
        why = rules.text(reason, "reason", 300, required=hidden)
        if hidden and len(why) < 5:
            raise Rejected("reason", "too_short")
    if hidden != r.hidden:
        counter = store().counters.locked(seen.target, seen.place)
        rules.count(counter, "ratings", -1 if hidden else 1, str(r.value))
        counter.updated_at = now()
        store().counters.save(counter)
    r.hidden, r.hidden_reason, r.hidden_by = hidden, why if hidden else "", ctx.actor.id if hidden else None
    store().ratings.save(r)
    ctx.changed("rating")
    return r
