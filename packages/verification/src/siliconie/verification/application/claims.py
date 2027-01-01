"""Making claims, and deciding them. ``own`` says whose: the caller's own (kept at the platform's root) or the
place's they work in."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, jobs, new_id
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Decided, Expired, Expiring, Submitted
from .ports import as_uuid, now, store

FILE = "verification.evidence"  # the storage purpose of evidence files
FILE_LIMITS = (15, ["image/*", "application/pdf"])
REMIND = "verification.claim.remind"


def home(ctx: Context, own: bool) -> UUID:
    if not own:
        return ctx.container.id
    root = containers.root()
    if root is None:
        raise Refused("no_such_place")
    return root.id


def get(ctx: Context, claim_id: Any, *, own: bool, lock: bool = False) -> e.Claim:
    """One of the caller's own, or one of this place's."""
    key = as_uuid(claim_id, "no_such_verification")
    found = store().claims.locked(key) if lock else store().claims.get(key)
    mine = found is not None and found.own == own and (
        found.person_id == ctx.actor.id if own else found.container_id == ctx.container.id)
    if not mine:
        raise Refused("no_such_verification")
    return found


def get_any(claim_id: Any, *, lock: bool = False) -> e.Claim:
    """Any claim, for platform staff."""
    key = as_uuid(claim_id, "no_such_verification")
    found = store().claims.locked(key) if lock else store().claims.get(key)
    if found is None:
        raise Refused("no_such_verification")
    return found


# -- evidence -------------------------------------------------------------------------------------------------------
def upload(ctx: Context, name: str, content_type: str, size: int, *, own: bool
           ) -> tuple[dict[str, Any], dict[str, Any]]:
    with system_context(home(ctx, own)) as there:
        return storage.start(there, name, content_type, size, purpose=FILE, person=ctx.actor.id, default=FILE_LIMITS)


def _attach(ctx: Context, claim: e.Claim, given: Any) -> None:
    items = list(given or [])
    have = store().evidence.of(claim.id)
    if len(have) + len(items) > e.MOST_EVIDENCE:
        raise Rejected("evidence", "too_much_evidence")
    with system_context(claim.container_id) as there:
        for item in items:
            raw = item.get("file") if isinstance(item, dict) else item
            try:
                key = raw if isinstance(raw, UUID) else UUID(str(raw))
            except ValueError:
                raise Rejected("evidence", "evidence_file_unknown") from None
            found = storage.file(there, key)
            if found is None or found["purpose"] != FILE or found["created_by"] != ctx.actor.id or \
                    store().evidence.uses_file(key):
                raise Rejected("evidence", "evidence_file_unknown")
            if found["status"] != "ready":
                storage.finish(there, key)
            label = str(item.get("label") or "")[:120] if isinstance(item, dict) else ""
            store().evidence.add(e.Evidence(id=new_id(), claim_id=claim.id, file_id=key, label=label,
                                            added_by=ctx.actor.id, added_at=now()))


def evidence_of(claim: e.Claim) -> list[dict[str, Any]]:
    """The claim's files, each with a short-lived link."""
    out = []
    with system_context(claim.container_id) as there:
        for item in store().evidence.of(claim.id):
            found = storage.file(there, item.file_id)
            if found is None or found["status"] != "ready":
                continue
            out.append({"id": str(item.id), "file": str(item.file_id), "label": item.label, "name": found["name"],
                        "content_type": found["content_type"], **storage.link(there, item.file_id)})
    return out


# -- claiming -------------------------------------------------------------------------------------------------------
def submit(ctx: Context, given: dict[str, Any], *, own: bool) -> e.Claim:
    """One claim of a kind may wait at a time for the same place or person."""
    place = home(ctx, own)
    person = ctx.actor.id if own else None
    kind = rules.kind(given.get("kind"))
    if store().claims.open_of(place, own, person, kind) is not None:
        raise Refused("verification_already_open")
    at = now()
    claim = e.Claim(id=new_id(), container_id=place, own=own, person_id=person, kind=kind,
                    title=rules.title(given.get("title")), details=rules.details(given.get("details")),
                    submitted_by=ctx.actor.id, submitted_at=at, created_at=at, updated_at=at)
    store().claims.add(claim)
    _attach(ctx, claim, given.get("evidence"))
    ctx.emit(Submitted(claim=claim.id, container=claim.container_id, person=person, kind=kind))
    ctx.changed("verification.claim", resource=claim.id)
    return claim


def bring_in(place: UUID, kind: str, title: str, details: dict[str, Any], status: str, *, source: str,
             submitted_at: datetime | None = None, decided_at: datetime | None = None, note: str = "",
             valid_until: datetime | None = None) -> tuple[e.Claim, bool]:
    """A place's claim as another system kept it, such as one being moved from: submitted, verified or rejected,
    with its own dates. Kept once per ``source`` (an id of the other system's): bringing it in again changes
    nothing. Answers the claim and whether it was new."""
    if status not in (e.SUBMITTED, e.VERIFIED, e.REJECTED):
        raise ValueError(f"cannot bring in a claim that is {status!r}")
    kind = rules.kind(kind)
    for c in store().claims.page(None, 500, place=place, kind=kind):
        if c.details.get("source") == source:
            return c, False
    at = now()
    kept = {**rules.details(details), "source": source}
    claim = e.Claim(id=new_id(), container_id=place, own=False, person_id=None, kind=kind,
                    title=rules.title(title), details=kept, status=status,
                    submitted_at=submitted_at or at, decided_at=decided_at if status != e.SUBMITTED else None,
                    note=note[:500] if status == e.REJECTED else "", method="imported" if status == e.VERIFIED else "",
                    valid_until=valid_until if status == e.VERIFIED else None, created_at=submitted_at or at,
                    updated_at=at)
    store().claims.add(claim)
    return claim, True


def attach_brought(claim_id: UUID, file_id: UUID, label: str) -> None:
    """Evidence for a claim brought in from another system: a ready file of the claim's place, kept for FILE."""
    claim = store().claims.get(claim_id)
    if claim is None:
        raise NotFound(code="no_such_verification")
    with system_context(claim.container_id) as there:
        found = storage.file(there, file_id)
    if found is None or found["purpose"] != FILE or found["status"] != "ready" or store().evidence.uses_file(file_id):
        raise ValueError("the file is not a ready evidence file of the claim's place")
    store().evidence.add(e.Evidence(id=new_id(), claim_id=claim.id, file_id=file_id, label=label[:120],
                                    added_by=None, added_at=now()))


def resubmit(ctx: Context, claim_id: Any, given: dict[str, Any], *, own: bool) -> e.Claim:
    """A rejected claim goes back with new details or evidence; a waiting one takes more evidence or new details."""
    claim = get(ctx, claim_id, own=own, lock=True)
    if claim.status not in (e.REJECTED, e.SUBMITTED):
        raise Refused(f"verification_{claim.status}")
    if "title" in given:
        claim.title = rules.title(given["title"])
    if "details" in given:
        claim.details = rules.details(given["details"])
    again = claim.status == e.REJECTED
    if again:
        if store().claims.open_of(claim.container_id, claim.own, claim.person_id, claim.kind) is not None:
            raise Refused("verification_already_open")
        rules.move(claim, e.SUBMITTED, now())
        claim.submitted_at, claim.submitted_by = now(), ctx.actor.id
        claim.reviewer_id = claim.review_started_at = claim.decided_by = claim.decided_at = None
        claim.checks, claim.method, claim.note = [], "", ""
    claim.updated_at = now()
    store().claims.save(claim)
    _attach(ctx, claim, given.get("evidence"))
    if again:
        ctx.emit(Submitted(claim=claim.id, container=claim.container_id, person=claim.person_id, kind=claim.kind))
    ctx.changed("verification.claim", resource=claim.id)
    return claim


def withdraw(ctx: Context, claim_id: Any, *, own: bool) -> e.Claim:
    claim = get(ctx, claim_id, own=own, lock=True)
    rules.move(claim, e.WITHDRAWN, now())
    store().claims.save(claim)
    ctx.changed("verification.claim", resource=claim.id)
    return claim


# -- deciding (platform staff) --------------------------------------------------------------------------------------
def _not_theirs(ctx: Context, claim: e.Claim) -> None:
    if ctx.actor.id in (claim.submitted_by, claim.person_id):
        raise Refused("own_verification")


def start(ctx: Context, claim_id: Any) -> e.Claim:
    claim = get_any(claim_id, lock=True)
    _not_theirs(ctx, claim)
    rules.move(claim, e.UNDER_REVIEW, now())
    claim.reviewer_id, claim.review_started_at = ctx.actor.id, now()
    store().claims.save(claim)
    ctx.changed("verification.claim", resource=claim.id)
    return claim


def _decided(ctx: Context, claim: e.Claim) -> None:
    store().claims.save(claim)
    ctx.emit(Decided(claim=claim.id, container=claim.container_id, person=claim.person_id, kind=claim.kind,
                     status=claim.status, by=ctx.actor.id))
    ctx.changed("verification.claim", resource=claim.id)


def verify(ctx: Context, claim_id: Any, given: dict[str, Any]) -> e.Claim:
    """Every check done is recorded; one that failed means it cannot be verified."""
    claim = get_any(claim_id, lock=True)
    _not_theirs(ctx, claim)
    checks = rules.checks(given.get("checks"))
    if not checks:
        raise Rejected("checks", "checks_needed")
    if any(c["result"] == e.FAILED for c in checks):
        raise Rejected("checks", "a_check_failed")
    method = rules.method(given.get("method"))
    until = parse_until(given.get("valid_until"))
    if until is not None and until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    if until is not None and until <= now():
        raise Rejected("valid_until", "date_passed")
    rules.move(claim, e.VERIFIED, now())
    claim.checks, claim.method, claim.valid_until = checks, method, until
    claim.note = str(given.get("note") or "")[:2000]
    claim.decided_by, claim.decided_at = ctx.actor.id, now()
    claim.reviewer_id = claim.reviewer_id or ctx.actor.id
    _decided(ctx, claim)
    _plan_reminders(ctx, claim)
    return claim


RECEIVED = ("email", "whatsapp", "in_person", "post", "other")  # how documents sent outside the system came


def upload_for(ctx: Context, place: Any, name: str, content_type: str, size: int
               ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Staff start uploading a file a place sent outside the system, to keep with a verification by hand."""
    found = containers.container_of(as_uuid(place, "place_not_found"))
    if found is None:
        raise NotFound(code="place_not_found")
    with system_context(found.id) as there:
        return storage.start(there, name, content_type, size, purpose=FILE, person=ctx.actor.id, default=FILE_LIMITS)


def record(ctx: Context, place: Any, given: dict[str, Any]) -> e.Claim:
    """Staff verify a place by hand: it sent its documents another way (email, WhatsApp, in person) and staff
    checked them. Kept as a verified claim, decided by that staff member, with how the documents came, a note,
    and the files if staff add them; the place is told as for any decision."""
    found = containers.container_of(as_uuid(place, "place_not_found"))
    if found is None:
        raise NotFound(code="place_not_found")
    kind = rules.kind(given.get("kind"))
    if store().claims.open_of(found.id, False, None, kind) is not None:
        raise Refused("verification_already_open")  # decide the one it sent instead
    received = str(given.get("received") or "")
    if received not in RECEIVED:
        raise Rejected("received", "received_invalid")
    note = rules.reason(given.get("note"))
    until = parse_until(given.get("valid_until"))
    if until is not None and until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    if until is not None and until <= now():
        raise Rejected("valid_until", "date_passed")
    at = now()
    checks = rules.checks(given.get("checks")) or [
        {"check": f"Documents received by {received.replace('_', ' ')} and checked by hand", "result": e.PASSED,
         "note": ""}]
    if any(c["result"] == e.FAILED for c in checks):
        raise Rejected("checks", "a_check_failed")
    claim = e.Claim(id=new_id(), container_id=found.id, own=False, person_id=None, kind=kind,
                    title=rules.title(given.get("title")),
                    details={**rules.details(given.get("details")), "received": received, "by_hand": True},
                    status=e.VERIFIED, submitted_by=None, submitted_at=at, reviewer_id=ctx.actor.id,
                    review_started_at=at, decided_by=ctx.actor.id, decided_at=at, note=note, checks=checks,
                    method=rules.method(given.get("method") or "document_review"), valid_until=until,
                    created_at=at, updated_at=at)
    store().claims.add(claim)
    _attach(ctx, claim, given.get("evidence"))
    _decided(ctx, claim)
    _plan_reminders(ctx, claim)
    return claim


def reject(ctx: Context, claim_id: Any, given: dict[str, Any]) -> e.Claim:
    claim = get_any(claim_id, lock=True)
    _not_theirs(ctx, claim)
    note = rules.reason(given.get("note"))
    rules.move(claim, e.REJECTED, now())
    claim.checks = rules.checks(given.get("checks"))
    claim.method = rules.method(given["method"]) if given.get("method") else ""
    claim.note, claim.decided_by, claim.decided_at = note, ctx.actor.id, now()
    claim.reviewer_id = claim.reviewer_id or ctx.actor.id
    _decided(ctx, claim)
    return claim


def revoke(ctx: Context, claim_id: Any, reason: Any) -> e.Claim:
    claim = get_any(claim_id, lock=True)
    claim.revoked_reason = rules.reason(reason, "reason")
    rules.move(claim, e.REVOKED, now())
    claim.decided_by, claim.decided_at = ctx.actor.id, now()
    _decided(ctx, claim)
    return claim


# -- standing -------------------------------------------------------------------------------------------------------
def standing(place: UUID | None = None, person: UUID | None = None) -> dict[str, datetime | None]:
    """What a place (or a person, for their own) has verified now: each kind with until when (None: no end)."""
    at = now()
    found = store().claims.verified_of(place, person is not None, person)
    out: dict[str, datetime | None] = {}
    for c in found:
        if not c.counts(at):
            continue
        if c.kind not in out or (out[c.kind] is not None and (c.valid_until is None or c.valid_until > out[c.kind])):
            out[c.kind] = c.valid_until
    return out


# -- reminders ------------------------------------------------------------------------------------------------------
def _plan_reminders(ctx: Context, claim: e.Claim) -> None:
    if claim.valid_until is None:
        return
    days = ctx.settings("verification.remind_days")
    days = e.REMIND_DAYS if days is None else int(days)
    until = claim.valid_until.isoformat()
    for when, expired in ((claim.valid_until - timedelta(days=days), False), (claim.valid_until, True)):
        if when > now():
            jobs.schedule(REMIND, {"id": str(claim.id), "valid_until": until, "expired": expired},
                          container=claim.container_id, at=when,
                          key=f"verification:remind:{claim.id}:{until}:{int(expired)}")


def remind(ctx: Context, claim_id: UUID, valid_until: str, expired: bool) -> str:
    """Run by a job. Nothing is said about a claim revoked since, or decided again with another date."""
    claim = store().claims.get(claim_id)
    if claim is None or claim.status != e.VERIFIED or claim.valid_until is None or \
            claim.valid_until.isoformat() != valid_until:
        return "idle"
    made = Expired if expired else Expiring
    ctx.emit(made(claim=claim.id, container=claim.container_id, person=claim.person_id, kind=claim.kind,
                  valid_until=claim.valid_until))
    return "said"


def parse_until(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        raise Rejected("valid_until", "invalid_date") from None
