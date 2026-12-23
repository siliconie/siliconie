"""Issuing passes and checking them at the door. A pass is issued by staff or by a package (events for a ticket,
training for a session), shown by its holder as a code or QR, and checked by door staff: each check is kept, let in
or not, and a mistaken admission can be undone."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Admitted, Issued, Undone
from .ports import as_uuid, now, store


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


def get(ctx: Context, pass_id: Any, *, lock: bool = False) -> e.Pass:
    key = as_uuid(pass_id, "id")
    p = store().passes.locked(key) if lock else store().passes.get(key)
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_pass")
    return p


def _code() -> str:
    for _ in range(20):
        code = rules.new_code()
        if not store().passes.code_taken(code):
            return code
    raise Refused("try_again")  # never in practice: 31^12 codes


def issue(ctx: Context, *, label: Any = "", person: Any = None, holder_name: Any = "", subject_kind: str = "",
          subject_id: Any = None, gates: Any = None, valid_from: Any = None, valid_until: Any = None,
          uses_allowed: Any = 1) -> e.Pass:
    who = as_uuid(person, "person")
    if who is not None and not containers.is_member(who, ctx.container.id, through_ancestors=True):
        from siliconie.identity.interface import api as identity

        if who not in identity.actors([who]):
            raise Rejected("person", "no_such_person")
    name = rules.text(holder_name, "holder_name", 200)
    if who is None and not name:
        raise Rejected("holder_name", "say_who_holds_it")
    try:
        uses = 1 if uses_allowed in (None, "") else int(uses_allowed)
    except (TypeError, ValueError):
        raise Rejected("uses_allowed", "invalid") from None
    if not 1 <= uses <= e.MOST_USES:
        raise Rejected("uses_allowed", "invalid_uses")
    start, end = _when(valid_from, "valid_from"), _when(valid_until, "valid_until")
    if start and end and end <= start:
        raise Rejected("valid_until", "ends_before_it_starts")
    p = e.Pass(id=new_id(), container_id=ctx.container.id, code=_code(),
               subject_kind=rules.text(subject_kind, "subject_kind", 60), subject_id=as_uuid(subject_id, "subject_id"),
               label=rules.text(label, "label", 200), person_id=who, holder_name=name, gates=rules.gates(gates),
               valid_from=start, valid_until=end, uses_allowed=uses, issued_by=ctx.actor.id if ctx.actor else None,
               issued_at=now())
    store().passes.add(p)
    ctx.emit(Issued(pass_id=p.id, container=p.container_id, person=who))
    ctx.changed("passes.pass", resource=p.id)
    return p


def revoke(ctx: Context, pass_id: Any, reason: Any) -> e.Pass:
    p = get(ctx, pass_id, lock=True)
    if p.status == e.REVOKED:
        raise Refused("pass_revoked")
    p.status, p.reason = e.REVOKED, rules.text(reason, "reason", 500, needed=True)
    store().passes.save(p)
    ctx.changed("passes.pass", resource=p.id)
    return p


def restore(ctx: Context, pass_id: Any) -> e.Pass:
    p = get(ctx, pass_id, lock=True)
    if p.status != e.REVOKED:
        raise Refused("pass_not_revoked")
    p.status, p.reason = (e.USED if p.uses >= p.uses_allowed else e.ACTIVE), ""
    store().passes.save(p)
    ctx.changed("passes.pass", resource=p.id)
    return p


def check(ctx: Context, code: Any, gate: Any = "", *, admit: bool = True) -> tuple[str, e.Pass | None, e.Scan | None]:
    """What the door makes of a code, and with ``admit``, letting them in when it opens. Every scan is kept, so a
    door can see a code tried twice."""
    gate_name = rules.text(gate, "gate", 60)
    found = store().passes.by_code(ctx.container.id, rules.clean(code), lock=admit)
    at = now()
    outcome = rules.judge(found, at, gate_name) if found is not None else e.UNKNOWN
    if not admit:
        return outcome, found, None
    if outcome == e.ADMITTED:
        found.uses += 1
        found.last_used_at = at
        if found.uses >= found.uses_allowed:
            found.status = e.USED
        store().passes.save(found)
        ctx.emit(Admitted(pass_id=found.id, container=found.container_id, subject_kind=found.subject_kind,
                          subject_id=found.subject_id, person=found.person_id, gate=gate_name))
        ctx.changed("passes.pass", resource=found.id)
    scan = e.Scan(id=new_id(), container_id=ctx.container.id, pass_id=found.id if found else None, at=at,
                  by=ctx.actor.id if ctx.actor else None, gate=gate_name, outcome=outcome)
    store().scans.add(scan)
    return outcome, found, scan


def undo(ctx: Context, scan_id: Any) -> e.Pass:
    """Take back an admission: a use is given back to the pass."""
    scan = store().scans.get(as_uuid(scan_id, "id"))
    if scan is None or scan.container_id != ctx.container.id:
        raise Refused("no_such_scan")
    if scan.outcome != e.ADMITTED or scan.undone:
        raise Refused("nothing_to_undo")
    p = store().passes.locked(scan.pass_id)
    scan.undone = True
    store().scans.save(scan)
    p.uses = max(0, p.uses - 1)
    if p.status == e.USED:
        p.status = e.ACTIVE
    store().passes.save(p)
    ctx.emit(Undone(pass_id=p.id, container=p.container_id, subject_kind=p.subject_kind, subject_id=p.subject_id,
                    person=p.person_id))
    ctx.changed("passes.pass", resource=p.id)
    return p


def revoke_all(ctx: Context, subject_kind: str, subject_id: UUID, reason: str) -> int:
    """Everything issued for something that was called off (an event cancelled)."""
    n = 0
    for p in store().passes.of_subject(subject_kind, subject_id):
        if p.container_id == ctx.container.id and p.status != e.REVOKED:
            p.status, p.reason = e.REVOKED, reason[:500]
            store().passes.save(p)
            n += 1
    return n
