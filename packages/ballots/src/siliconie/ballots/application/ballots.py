"""Putting a question to a group: a ballot is drafted, opens (now or at a time), takes one ballot paper from each
person who may vote, and closes (by hand or at its time) with a result."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Cancelled, Closed, Closing, Opened
from .ports import as_uuid, now, store

OPEN_DUE, CLOSE_DUE, REMIND = "ballots.ballot.open_due", "ballots.ballot.close_due", "ballots.ballot.remind"


def _when(value: Any, field: str) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        found = value
    else:
        try:
            found = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            raise Rejected(field, "invalid") from None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def get(ctx: Context, ballot_id: Any, *, lock: bool = False) -> e.Ballot:
    key = as_uuid(ballot_id, "id")
    b = store().ballots.locked(key) if lock else store().ballots.get(key)
    if b is None or b.container_id != ctx.container.id:
        raise Refused("no_such_ballot")
    return b


def _options(ctx: Context, ballot: UUID, given: Any) -> list[e.Option]:
    out = []
    for i, o in enumerate(given or []):
        if isinstance(o, str):
            o = {"label": o}
        if not isinstance(o, dict):
            raise Rejected("options", "invalid_option")
        person = as_uuid(o.get("person"), "options")
        if person is not None and not containers.is_member(person, ctx.container.id):
            raise Rejected("options", "candidate_not_a_member")
        out.append(e.Option(id=new_id(), ballot_id=ballot, label=rules.text(o.get("label"), "options", 200, needed=True),
                            position=i, person_id=person))
    return out


def _people(ctx: Context, given: Any) -> list[UUID]:
    out: list[UUID] = []
    for p in given or []:
        person = as_uuid(p, "people")
        if not containers.is_member(person, ctx.container.id):
            raise Rejected("people", "voter_not_a_member")
        if person not in out:
            out.append(person)
    if len(out) > e.MOST_LISTED:
        raise Rejected("people", "too_many_voters")
    return out


FIELDS = ("title", "description", "kind", "choice", "most", "seats", "secret", "live", "voters", "quorum", "opens_at",
          "closes_at")


def _apply(ctx: Context, b: e.Ballot, given: dict[str, Any]) -> None:
    if "title" in given:
        b.title = rules.text(given["title"], "title", 200, needed=True)
    if "description" in given:
        b.description = rules.text(given["description"], "description", 5000)
    for k in ("kind", "choice", "voters"):
        if given.get(k) is not None:
            setattr(b, k, str(given[k]))
    for k in ("most", "seats", "quorum"):
        if given.get(k) is not None:
            try:
                setattr(b, k, int(given[k]))
            except (TypeError, ValueError):
                raise Rejected(k, "invalid") from None
    for k in ("secret", "live"):
        if given.get(k) is not None:
            setattr(b, k, bool(given[k]))
    for k in ("opens_at", "closes_at"):
        if k in given:
            setattr(b, k, _when(given[k], k))


def create(ctx: Context, given: dict[str, Any]) -> e.Ballot:
    at = now()
    b = e.Ballot(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=at)
    _apply(ctx, b, given)
    if not b.title:
        raise Rejected("title", "required")
    options = _options(ctx, b.id, given.get("options")) or (
        [e.Option(id=new_id(), ballot_id=b.id, label=label, position=i) for i, label in enumerate(("Yes", "No"))]
        if b.kind == e.VOTE else [])
    if b.kind not in e.KINDS:
        raise Rejected("kind", "invalid_ballot_kind")
    store().ballots.add(b)
    store().options.replace(b.id, options)
    store().electors.set_listed(b.id, _people(ctx, given.get("people")))
    ctx.changed("ballots.ballot", resource=b.id)
    return b


def update(ctx: Context, ballot_id: Any, given: dict[str, Any]) -> e.Ballot:
    b = get(ctx, ballot_id, lock=True)
    rules.editable(b)
    _apply(ctx, b, given)
    store().ballots.save(b)
    if "options" in given:
        store().options.replace(b.id, _options(ctx, b.id, given["options"]))
    if "people" in given:
        store().electors.set_listed(b.id, _people(ctx, given["people"]))
    ctx.changed("ballots.ballot", resource=b.id)
    return b


def open_(ctx: Context, ballot_id: Any) -> e.Ballot:
    """Open it now, or at its ``opens_at`` if that is still to come."""
    b = get(ctx, ballot_id, lock=True)
    rules.editable(b)
    rules.check(b, store().options.of(b.id))
    at = now()
    if b.closes_at is not None and b.closes_at <= at:
        raise Rejected("closes_at", "closing_passed")
    if b.voters == e.LISTED and not store().electors.listed(b.id):
        raise Rejected("people", "name_the_voters")
    if b.opens_at is not None and b.opens_at > at:
        b.status = e.SCHEDULED
        store().ballots.save(b)
        jobs.schedule(OPEN_DUE, {"id": str(b.id)}, container=b.container_id, at=b.opens_at,
                      key=f"ballots:open:{b.id}:{b.opens_at.isoformat()}")
        ctx.changed("ballots.ballot", resource=b.id)
        return b
    return _start(ctx, b, at)


def _start(ctx: Context, b: e.Ballot, at: datetime) -> e.Ballot:
    if b.voters == e.MEMBERS:
        store().electors.fill(b.id, containers.member_ids(b.container_id, e.MOST_LISTED))
    b.eligible = store().electors.counts(b.id)[0]
    b.status, b.opened_at = e.OPEN, at
    store().ballots.save(b)
    if b.closes_at is not None:
        jobs.schedule(CLOSE_DUE, {"id": str(b.id)}, container=b.container_id, at=b.closes_at,
                      key=f"ballots:close:{b.id}:{b.closes_at.isoformat()}")
        before = b.closes_at - timedelta(days=1)
        if before > at + timedelta(hours=1):
            jobs.schedule(REMIND, {"id": str(b.id)}, container=b.container_id, at=before,
                          key=f"ballots:remind:{b.id}:{b.closes_at.isoformat()}")
    ctx.emit(Opened(ballot=b.id, container=b.container_id))
    ctx.changed("ballots.ballot", resource=b.id)
    return b


def open_due(ctx: Context, ballot_id: UUID) -> str:
    b = store().ballots.locked(ballot_id)
    if b is None or b.status != e.SCHEDULED:
        return "skipped"
    at = now()
    if b.opens_at is not None and b.opens_at > at + timedelta(seconds=5):
        return "skipped"  # moved later since
    _start(ctx, b, at)
    return "opened"


def close(ctx: Context, ballot_id: Any, *, by_hand: bool = True) -> e.Ballot:
    b = get(ctx, ballot_id, lock=True) if by_hand else store().ballots.locked(ballot_id)
    if b is None or b.status != e.OPEN:
        raise Refused("ballot_not_open")
    cast = store().electors.counts(b.id)[1]
    b.result = rules.result(b, store().options.of(b.id), store().choices.tally(b.id), cast)
    b.status, b.closed_at = e.CLOSED, now()
    store().ballots.save(b)
    ctx.emit(Closed(ballot=b.id, container=b.container_id, quorum_met=b.result["quorum_met"]))
    ctx.changed("ballots.ballot", resource=b.id)
    return b


def close_due(ctx: Context, ballot_id: UUID) -> str:
    b = store().ballots.get(ballot_id)
    if b is None or b.status != e.OPEN or b.closes_at is None or b.closes_at > now() + timedelta(seconds=5):
        return "skipped"
    close(ctx, ballot_id, by_hand=False)
    return "closed"


def cancel(ctx: Context, ballot_id: Any, reason: Any) -> e.Ballot:
    b = get(ctx, ballot_id, lock=True)
    if b.status not in (e.DRAFT, e.SCHEDULED, e.OPEN):
        raise Refused(f"ballot_{b.status}")
    b.reason = rules.text(reason, "reason", 500, needed=True)
    was_open = b.status == e.OPEN
    b.status, b.closed_at = e.CANCELLED, now()
    store().ballots.save(b)
    if was_open:
        ctx.emit(Cancelled(ballot=b.id, container=b.container_id))
    ctx.changed("ballots.ballot", resource=b.id)
    return b


# -- voting ---------------------------------------------------------------------------------------------------------
def vote(ctx: Context, ballot_id: Any, chosen: list[Any]) -> e.Ballot:
    """One ballot paper per person. In an open (not secret) ballot they may change it while it is open; a secret one
    names nobody, so it stands as cast."""
    b = get(ctx, ballot_id, lock=True)
    if b.status != e.OPEN:
        raise Refused("ballot_not_open")
    if b.closes_at is not None and b.closes_at <= now():
        raise Refused("ballot_not_open")
    me = store().electors.locked(b.id, ctx.actor.id)
    if me is None:
        raise Refused("not_a_voter")
    if me.voted_at is not None and b.secret:
        raise Refused("already_voted")
    picked = rules.picks(b, store().options.of(b.id), chosen)
    if me.voted_at is not None:
        store().choices.clear(b.id, ctx.actor.id)
    store().choices.put(b.id, None if b.secret else ctx.actor.id, picked)
    store().electors.voted(me, now())
    ctx.changed("ballots.ballot", resource=b.id)
    return b


def may_vote(b: e.Ballot, person: UUID) -> bool:
    if b.status in (e.OPEN, e.CLOSED):
        return store().electors.of(b.id, person) is not None
    return b.voters == e.MEMBERS or person in store().electors.listed(b.id)


def counts_now(b: e.Ballot) -> dict[str, Any]:
    """The count so far, for staff or (with ``live``) voters, while it is open."""
    return rules.result(b, store().options.of(b.id), store().choices.tally(b.id), store().electors.counts(b.id)[1])


def remind(ctx: Context, ballot_id: UUID) -> str:
    b = store().ballots.get(ballot_id)
    if b is None or b.status != e.OPEN:
        return "skipped"
    ctx.emit(Closing(ballot=b.id, container=b.container_id, waiting=store().electors.waiting(b.id)))
    return "reminded"
