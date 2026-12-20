"""How contracts are shown, to staff and to the contractor. Money is decimal strings, without VAT unless it says."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from siliconie.approvals.interface import api as approvals
from siliconie.boq.interface import api as boq
from siliconie.container.interface import api as containers

from ..application import certificates, documents, payments, people, working
from ..application.ports import CERTIFICATE, CHANGE, CONTRACT, store, today
from ..domain import entities as e
from ..domain import rules


def money(value: Any) -> str | None:
    return None if value is None else f"{value:.2f}"


def _plain(value: Any) -> str:
    out = f"{value:f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


# -- contracts ------------------------------------------------------------------------------------------------------
def brief(c: e.Contract) -> dict[str, Any]:
    return {"id": c.id, "place": c.container_id, "title": c.title, "reference": c.reference, "status": c.status,
            "sum": money(c.sum), "currency": c.currency, "starts_on": c.starts_on, "ends_on": c.ends_on,
            "contractor": {"place": c.place_id, "person": None if c.place_id else c.person_id}}


def page(out: dict[str, Any], found: list[e.Contract]) -> dict[str, Any]:
    """A page of contracts, with each contractor's name."""
    names = people.contractors(found)
    for row in out["items"]:
        row["contractor"]["name"] = names.get(row["id"], "")
    return out


def _terms(c: e.Contract) -> dict[str, Any]:
    out: dict[str, Any] = {k: _plain(getattr(c, k)) for k in (
        "vat_rate", "retention_rate", "retention_limit", "release_rate", "advance_rate", "recovery_rate",
        "damages_limit")}
    return {**out, "damages_per_day": money(c.damages_per_day), "payment_days": c.payment_days,
            "defects_days": c.defects_days, "remeasured": c.remeasured}


def _so_far(c: e.Contract, done: list[tuple[e.Certificate, e.Statement]]) -> dict[str, Any]:
    """Where the money stands, from what was certified."""
    last = done[-1][1] if done else None
    payable, paid = sum((x.payable for x, _ in done), e.ZERO), sum((x.paid for x, _ in done), e.ZERO)
    return {"work": money(last.work if last else e.ZERO), "certified": money(last.certified if last else e.ZERO),
            "retention_held": money(last.held if last else e.ZERO),
            "advance_left": money(last.advance - last.recovered if last else e.ZERO),
            "carried": money(last.carried if last else e.ZERO),
            "payable": money(payable), "paid": money(paid), "unpaid": money(payable - paid)}  # these with VAT


def _common(c: e.Contract) -> dict[str, Any]:
    done = certificates.certified(c)
    return {**brief(c), "contractor": {**brief(c)["contractor"], "name": people.contractors([c])[c.id]},
            "place_name": containers.names([c.container_id]).get(c.container_id, ""), "description": c.description,
            "terms": _terms(c), "advance": money(c.advance), "reason": c.reason,
            "bill": boq.priced(c.version_id, c.offer_id) if c.offer_id else None,
            "documents": documents.links(c.container_id, c.documents), "completed_on": c.completed_on,
            "defects_until": c.defects_until, "ended_on": c.ended_on, "signed_at": c.signed_at,
            "late_days": rules.days_late(c, today(c.container_id)) if c.status in e.SIGNED else 0,
            "so_far": _so_far(c, done),
            "retention": [{**r, **{k: money(r[k]) for k in ("withheld", "released", "held")}}
                          for r in rules.ledger(done)]}


def inside(ctx: Context, c: e.Contract) -> dict[str, Any]:
    """For staff of the place that has the work done."""
    return {**_common(c), "source": {"type": c.source_type, "id": c.source_id} if c.source_id else None,
            "bill_id": c.bill_id, "approval": _approval(ctx, CONTRACT, c.id), "created_at": c.created_at,
            "changes": [{**_change(x), "approval": _approval(ctx, CHANGE, x.id)} for x in store().changes.of(c.id)],
            "certificates": [cert_brief(x) for x in store().certificates.of(c.id)]}


def outside(c: e.Contract) -> dict[str, Any]:
    """For the contractor: not what is still being decided."""
    return {**_common(c), "changes": [_change(x) for x in store().changes.of(c.id) if working.sees_change(x)],
            "certificates": [cert_outside_brief(x) for x in store().certificates.of(c.id) if working.sees(x)]}


def _approval(ctx: Context, subject_type: str, key: Any) -> dict[str, Any] | None:
    asked = approvals.latest(ctx, subject_type, key)
    return {"id": asked["id"], "status": asked["status"]} if asked else None


def _change(x: e.Change) -> dict[str, Any]:
    return {"id": x.id, "number": x.number, "title": x.title, "reason": x.reason, "days": x.days,
            "version": x.version_id, "before": money(x.before), "after": money(x.after), "status": x.status,
            "answer": x.answer, "created_at": x.created_at, "finished_at": x.finished_at}


def change(c: e.Contract, x: e.Change) -> dict[str, Any]:
    """With the bill as it would be, at the agreed rates."""
    return {**_change(x), "bill": boq.priced(x.version_id, c.offer_id) if x.version_id else None}


# -- certificates ---------------------------------------------------------------------------------------------------
def cert_brief(x: e.Certificate) -> dict[str, Any]:
    certified = x.status == e.CERTIFIED
    return {"id": x.id, "number": x.number, "kind": x.kind, "status": x.status, "claimed": money(x.claimed),
            "by_contractor": x.by_contractor, "valued_on": x.valued_on, "submitted_at": x.submitted_at,
            "certified_at": x.certified_at, "due_on": x.due_on,
            "payable": money(x.payable) if certified else None, "paid": money(x.paid) if certified else None}


def cert_outside_brief(x: e.Certificate) -> dict[str, Any]:
    out = cert_brief(x)
    return {**out, "status": e.SUBMITTED if x.status == e.APPROVING else x.status}


def _statement(s: e.Statement) -> dict[str, Any]:
    out = {k: money(getattr(s, k)) for k in (
        "work", "withheld", "released", "advance", "recovered", "damages", "deducted", "to_date", "before", "due",
        "carried", "vat", "payable")}
    return {**out, "held": money(s.held)}


def _payments(x: e.Certificate) -> list[dict[str, Any]]:
    return [{"id": p.id, "kind": p.kind, "amount": money(p.amount), "paid_on": p.paid_on, "method": p.method,
             "reference": p.reference, "void": p.voided_at is not None, "void_reason": p.void_reason,
             "online": p.online}
            for p in store().payments.of(x.contract_id) if p.certificate_id == x.id]


def _work(x: e.Certificate) -> dict[str, Any] | None:
    found = certificates.measured(x)
    return None if found is None else {k: found[k] for k in ("number", "value", "previous", "this_time", "over",
                                                             "lines")}


def _full(c: e.Contract, x: e.Certificate) -> dict[str, Any]:
    return {"currency": c.currency, "note": x.note, "documents": documents.links(documents.home(c.place_id),
                                                                                 x.documents),
            "claim": x.claim, "work": _work(x), "statement": _statement(certificates.statement(c, x)),
            "deductions": x.deductions, "remarks": x.remarks, "reason": x.reason, "payments": _payments(x)}


def cert_inside(ctx: Context, c: e.Contract, x: e.Certificate) -> dict[str, Any]:
    """For staff: what it comes to as it stands. A claim still being written shows that, and no more."""
    if x.status == e.DRAFT:
        return {**cert_brief(x), "statement": None, "work": None}
    assert x.valued_on
    return {**cert_brief(x), **_full(c, x), "late_days": rules.days_late(c, x.valued_on),
            "most_damages": money(rules.most_damages(c, x.valued_on)), "approval": _approval(ctx, CERTIFICATE, x.id),
            "online": {"methods": payments.methods(c, x), "waiting": payments.waiting(x)}}


def cert_outside(c: e.Contract, x: e.Certificate) -> dict[str, Any]:
    """For the contractor: what they claimed while it is being valued, then what was certified."""
    if x.status in (e.SUBMITTED, e.APPROVING):
        return {**cert_outside_brief(x), "currency": c.currency, "note": x.note, "claim": x.claim,
                "documents": documents.links(documents.home(c.place_id), x.documents), "work": None,
                "statement": None}
    return {**cert_outside_brief(x), **_full(c, x)}
