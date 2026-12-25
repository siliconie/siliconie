"""The schemes a place takes, patients' cover, and claims. A claim is for one visit, against the patient's cover
that was valid on the day they came; one claim per visit and cover. Drafted with what the visit cost, it is
submitted to the scheme, which approves it in full, in part or rejects it; then the payment is recorded. What a
claim was submitted with never changes."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Decided, Paid
from .ports import as_uuid, health, now, store


def set_scheme(ctx: Context, key: Any, given: dict[str, Any]) -> e.Scheme:
    sid = as_uuid(key, "id")
    if sid is None:
        s = e.Scheme(id=new_id(), container_id=ctx.container.id, name="")
    else:
        s = store().schemes.get(sid)
        if s is None or s.container_id != ctx.container.id:
            raise Refused("no_such_scheme")
    if "name" in given or sid is None:
        s.name = rules.text(given.get("name", s.name), "name", 120, needed=True)
    if "kind" in given:
        s.kind = str(given["kind"] or "private").strip().lower()
        if s.kind not in e.KINDS:
            raise Rejected("kind", "invalid_scheme_kind")
    for name, most in (("code", 40), ("contact", 200)):
        if name in given:
            setattr(s, name, rules.text(given[name], name, most))
    if "currency" in given:
        s.currency = rules.text(given["currency"], "currency", 3, needed=True).upper()
    if "active" in given:
        s.active = bool(given["active"])
    (store().schemes.add if sid is None else store().schemes.save)(s)
    ctx.changed("insurance.scheme", resource=s.id)
    return s


def scheme(ctx: Context, key: Any) -> e.Scheme:
    s = store().schemes.get(as_uuid(key, "scheme")) if key else None
    if s is None or s.container_id != ctx.container.id:
        raise Refused("no_such_scheme")
    return s


def add_cover(ctx: Context, patient: Any, given: dict[str, Any]) -> e.Cover:
    pid = as_uuid(patient, "patient")
    if pid is None or not health().patient(ctx.container.id, pid):
        raise Refused("no_such_patient")
    s = scheme(ctx, given.get("scheme"))
    if not s.active:
        raise Refused("scheme_not_taken")
    member = rules.text(given.get("member_number"), "member_number", 40, needed=True)
    if store().covers.by_member(s.id, member) is not None:
        raise Refused("member_number_taken")
    c = e.Cover(id=new_id(), container_id=ctx.container.id, patient_id=pid, scheme_id=s.id, member_number=member,
                holder=rules.text(given.get("holder"), "holder", 160),
                valid_from=rules.day(given.get("valid_from"), "valid_from"),
                valid_to=rules.day(given.get("valid_to"), "valid_to"))
    if c.valid_from and c.valid_to and c.valid_to < c.valid_from:
        raise Rejected("valid_to", "ends_before_it_starts")
    store().covers.add(c)
    health().looked(ctx, pid, "changed", f"insurance cover {s.name}")
    ctx.changed("insurance.cover", resource=c.id)
    return c


def end_cover(ctx: Context, key: Any) -> e.Cover:
    c = store().covers.get(as_uuid(key, "id"))
    if c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_cover")
    c.active = False
    store().covers.save(c)
    ctx.changed("insurance.cover", resource=c.id)
    return c


def covers_of(ctx: Context, patient: Any) -> list[e.Cover]:
    pid = as_uuid(patient, "patient")
    if pid is None or not health().patient(ctx.container.id, pid):
        raise Refused("no_such_patient")
    return [c for c in store().covers.of_patient(pid) if c.container_id == ctx.container.id]


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Claim:
    cid = as_uuid(key, "id")
    c = (store().claims.locked(cid) if lock else store().claims.get(cid)) if cid else None
    if c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_insurance_claim")
    return c


def draft(ctx: Context, visit: Any, cover: Any, items: Any) -> e.Claim:
    place = ctx.container.id
    vid = as_uuid(visit, "visit")
    v = health().visit(place, vid) if vid else None
    if v is None:
        raise Refused("no_such_visit")
    if v["status"] == "cancelled":
        raise Refused("visit_cancelled")
    c = store().covers.get(as_uuid(cover, "cover")) if cover else None
    if c is None or c.container_id != place or c.patient_id != v["patient"]:
        raise Refused("no_such_cover")
    tz = ZoneInfo(str(ctx.settings("insurance.time_zone") or "Africa/Dar_es_Salaam"))
    on = (v["arrived_at"] or now()).astimezone(tz).date()  # the day the patient came, where the place is
    if not c.active or not rules.covers(c.valid_from, c.valid_to, on):
        raise Refused("not_covered_that_day")
    if any(x.cover_id == c.id and x.status != e.REJECTED for x in store().claims.of_visit(v["id"])):
        raise Refused("visit_claimed_already")
    made, total = rules.items(items)
    s = store().schemes.get(c.scheme_id)
    at = now()
    claim = e.Claim(id=new_id(), container_id=place, number="", visit_id=v["id"], patient_id=v["patient"],
                    cover_id=c.id, scheme_id=c.scheme_id, currency=s.currency if s else "TZS", items=made,
                    total=total, created_by=ctx.actor.id, created_at=at)
    claim.number = f"CLM-{at.year}-{store().claims.next_number(place, at.year):05d}"
    store().claims.add(claim)
    health().looked(ctx, claim.patient_id, "changed", f"insurance claim {claim.number}")
    ctx.changed("insurance.claim", resource=claim.id)
    return claim


def change(ctx: Context, key: Any, items: Any) -> e.Claim:
    c = get(ctx, key, lock=True)
    if c.status != e.DRAFT:
        raise Refused("claim_submitted")
    c.items, c.total = rules.items(items)
    store().claims.save(c)
    ctx.changed("insurance.claim", resource=c.id)
    return c


def submit(ctx: Context, key: Any) -> e.Claim:
    c = get(ctx, key, lock=True)
    if c.status != e.DRAFT:
        raise Refused("claim_submitted")
    c.status, c.submitted_at = e.SUBMITTED, now()
    store().claims.save(c)
    ctx.changed("insurance.claim", resource=c.id)
    return c


def decide(ctx: Context, key: Any, approved: Any, note: Any = "", reference: Any = "") -> e.Claim:
    """Record the scheme's answer: the amount it approved (all, part or nothing)."""
    c = get(ctx, key, lock=True)
    if c.status != e.SUBMITTED:
        raise Refused("claim_not_submitted" if c.status == e.DRAFT else "claim_decided")
    amount = rules.money(approved, "approved", zero=True)
    if amount > c.total:
        raise Rejected("approved", "more_than_claimed")
    c.approved = amount
    c.status = e.APPROVED if amount == c.total else (e.REJECTED if amount == 0 else e.PARTLY)
    c.decision_note = rules.text(note, "note", 500)
    if c.status != e.APPROVED and not c.decision_note:
        raise Rejected("note", "say_why_it_was_cut")
    c.reference, c.decided_at = rules.text(reference, "reference", 60), now()
    store().claims.save(c)
    ctx.emit(Decided(claim=c.id, container=c.container_id, status=c.status, approved=amount))
    ctx.changed("insurance.claim", resource=c.id)
    return c


def paid(ctx: Context, key: Any, reference: Any) -> e.Claim:
    c = get(ctx, key, lock=True)
    if c.status not in (e.APPROVED, e.PARTLY):
        raise Refused("claim_paid" if c.status == e.PAID else "claim_not_approved")
    c.paid_reference = rules.text(reference, "reference", 60, needed=True)
    c.status, c.paid_at = e.PAID, now()
    store().claims.save(c)
    ctx.emit(Paid(claim=c.id, container=c.container_id, amount=c.approved or Decimal("0.00")))
    ctx.changed("insurance.claim", resource=c.id)
    return c


def claims(ctx: Context, status: str = "", scheme_id: Any = None) -> list[e.Claim]:
    statuses = [status] if status else list(e.STATUSES)
    if any(s not in e.STATUSES for s in statuses):
        raise Rejected("status", "invalid_claim_status")
    return store().claims.of_place(ctx.container.id, statuses, as_uuid(scheme_id, "scheme"))


def owed(ctx: Context) -> list[dict[str, Any]]:
    """Per scheme: what is waiting for an answer, and what was approved and not yet paid."""
    out: dict[UUID, dict[str, Any]] = {}
    for c in store().claims.of_place(ctx.container.id, [e.SUBMITTED, e.APPROVED, e.PARTLY], limit=10_000):
        row = out.setdefault(c.scheme_id, {"scheme": c.scheme_id, "currency": c.currency, "waiting": 0,
                                           "waiting_amount": Decimal("0.00"), "to_be_paid": 0,
                                           "to_be_paid_amount": Decimal("0.00")})
        if c.status == e.SUBMITTED:
            row["waiting"] += 1
            row["waiting_amount"] += c.total
        else:
            row["to_be_paid"] += 1
            row["to_be_paid_amount"] += c.approved or Decimal("0.00")
    return list(out.values())
