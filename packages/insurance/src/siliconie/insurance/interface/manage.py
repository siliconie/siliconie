"""Insurance (``manage``): the place's schemes, patients' cover, and claims to schemes for visits."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import claiming
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage"]
READ, COVER, CLAIM, SETUP = "insurance.read", "insurance.cover", "insurance.claim", "insurance.setup"
PERMISSIONS = [READ, COVER, CLAIM, SETUP]


@dataclass
class SchemeSet:
    id: UUID | None = None
    name: str | None = None
    kind: str | None = None  # public, private, employer or community
    code: str | None = None
    contact: str | None = None
    currency: str | None = None
    active: bool | None = None
    copay_percent: int | None = None  # the share of covered charges the patient pays, 0 by default


@command("insurance.scheme.set", permission=SETUP, audiences=MANAGE)
def scheme_set(ctx: Context, data: SchemeSet) -> dict[str, Any]:
    with refusals():
        given = {k: getattr(data, k) for k in ("name", "kind", "code", "contact", "currency", "active",
                                               "copay_percent")
                 if getattr(data, k) is not None}
        return shapes.scheme(claiming.set_scheme(ctx, data.id, given))


@dataclass
class Nothing:
    pass


@query("insurance.scheme.list", permission=READ, audiences=MANAGE)
def scheme_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.scheme(s) for s in store().schemes.of(ctx.container.id)]}


@dataclass
class CoverAdd:
    patient: UUID
    scheme: UUID
    member_number: str
    holder: str = ""
    valid_from: date | None = None
    valid_to: date | None = None
    copay_percent: int | None = None  # none: the scheme's


@command("insurance.cover.add", permission=COVER, audiences=MANAGE)
def cover_add(ctx: Context, data: CoverAdd) -> dict[str, Any]:
    with refusals():
        return shapes.cover(claiming.add_cover(ctx, data.patient, {
            "scheme": data.scheme, "member_number": data.member_number, "holder": data.holder,
            "valid_from": data.valid_from, "valid_to": data.valid_to, "copay_percent": data.copay_percent}))


@dataclass
class One:
    id: UUID


@command("insurance.cover.end", permission=COVER, audiences=MANAGE)
def cover_end(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.cover(claiming.end_cover(ctx, data.id))


@dataclass
class Patient:
    patient: UUID


@query("insurance.cover.list", permission=READ, audiences=MANAGE)
def cover_list(ctx: Context, data: Patient) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.cover(c) for c in claiming.covers_of(ctx, data.patient)]}


@dataclass
class Draft:
    visit: UUID
    cover: UUID
    items: list[dict] = field(default_factory=list)  # [{"description", "code", "quantity", "amount"}]


@command("insurance.claim.draft", permission=CLAIM, audiences=MANAGE)
def claim_draft(ctx: Context, data: Draft) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claiming.draft(ctx, data.visit, data.cover, data.items))


@dataclass
class Change:
    id: UUID
    items: list[dict] = field(default_factory=list)


@command("insurance.claim.change", permission=CLAIM, audiences=MANAGE)
def claim_change(ctx: Context, data: Change) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claiming.change(ctx, data.id, data.items))


@command("insurance.claim.submit", permission=CLAIM, audiences=MANAGE)
def claim_submit(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claiming.submit(ctx, data.id))


@dataclass
class Decide:
    id: UUID
    approved: Decimal  # what the scheme approved: all, part or 0
    note: str = ""  # why, when it cut or rejected the claim
    reference: str = ""


@command("insurance.claim.decide", permission=CLAIM, audiences=MANAGE)
def claim_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claiming.decide(ctx, data.id, data.approved, data.note, data.reference))


@dataclass
class Paid:
    id: UUID
    reference: str


@command("insurance.claim.paid", permission=CLAIM, audiences=MANAGE)
def claim_paid(ctx: Context, data: Paid) -> dict[str, Any]:
    with refusals():
        return shapes.claim(claiming.paid(ctx, data.id, data.reference))


@dataclass
class Claims:
    status: str = ""
    scheme: UUID | None = None


@query("insurance.claim.list", permission=READ, audiences=MANAGE)
def claim_list(ctx: Context, data: Claims) -> dict[str, Any]:
    with refusals():
        return {"items": [shapes.claim(c) for c in claiming.claims(ctx, data.status, data.scheme)]}


@query("insurance.owed", permission=READ, audiences=MANAGE)
def claim_owed(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Per scheme: claims waiting for an answer, and approved claims not yet paid."""
    return {"items": claiming.owed(ctx)}



@dataclass
class VisitBill:
    visit: UUID
    lines: list[dict]  # [{"description", "code", "quantity", "amount", "covered"}]; covered is true by default
    cover: UUID | None = None  # none: the patient pays everything
    currency: str | None = None  # without cover; with cover, the scheme's


@command("insurance.visit.bill", permission=CLAIM, audiences=MANAGE)
def visit_bill(ctx: Context, data: VisitBill) -> dict[str, Any]:
    """Split a visit's charges once: the scheme's share becomes a draft claim, and the patient's share an invoice
    where billing is installed."""
    with refusals():
        b, c = claiming.bill_visit(ctx, data.visit, data.cover, data.lines, data.currency)
        return {**shapes.bill(b), "claim": shapes.claim(c) if c else None}


@dataclass
class OfVisit:
    visit: UUID


@query("insurance.visit.bill_show", permission=READ, audiences=MANAGE)
def visit_bill_show(ctx: Context, data: OfVisit) -> dict[str, Any]:
    b = store().bills.of_visit(data.visit)
    if b is None or b.container_id != ctx.container.id:
        return {"bill": None}
    return {"bill": shapes.bill(b)}

OPERATIONS = [visit_bill, visit_bill_show, scheme_set, scheme_list, cover_add, cover_end, cover_list, claim_draft, claim_change, claim_submit,
              claim_decide, claim_paid, claim_list, claim_owed]
