"""Contracts for the staff of the place that has the work done (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query

from ..application import agreements, certificates, changes, documents, payments
from ..application.ports import CONTRACT, refusals
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, VALUE, CERTIFY, PAY = ("contracts.read", "contracts.manage", "contracts.value", "contracts.certify",
                                    "contracts.pay")
PERMISSIONS = [READ, WRITE, VALUE, CERTIFY, PAY]


def _again(ctx: Context, contract_id: UUID) -> dict[str, Any]:
    return shapes.inside(ctx, agreements.get(ctx, contract_id))

ONLINE_LIMIT = (Limit(10, 60, per="actor"), Limit(60, 3600, per="actor"))

def _given(data: Any, *but: str) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in but and (v := getattr(data, f.name)) is not None}


@dataclass
class One:
    id: UUID


@dataclass
class WithReason:
    id: UUID
    reason: str


@dataclass
class WithNote:
    id: UUID
    note: str = ""  # for whoever approves


# -- contracts ------------------------------------------------------------------------------------------------------
@dataclass
class Filter(Page):
    status: str = ""


@query("contracts.contract.list", permission=READ, audiences=MANAGE)
def contract_list(ctx: Context, data: Filter) -> dict[str, Any]:
    found: list[e.Contract] = []

    def fetch(after: str | None, limit: int) -> list[e.Contract]:
        found[:] = agreements.listed(ctx, data.status, after, limit)
        return found

    return shapes.page(page_of(ctx, fetch, data, shapes.brief), found)


@query("contracts.contract.show", permission=READ, audiences=MANAGE)
def contract_show(ctx: Context, data: One) -> dict[str, Any]:
    """A contract with its terms, the bill at the agreed rates, changes, certificates, and where the money stands."""
    with refusals():
        return _again(ctx, data.id)


@dataclass
class CreateContract:
    bill: UUID  # one of the place's bills, whose rates are the agreed ones
    place: UUID | None = None  # the contractor: a place, or
    person: UUID | None = None  # a person
    title: str | None = None  # the bill's unless said
    reference: str | None = None


@command("contracts.contract.create", permission=WRITE, audiences=MANAGE)
def contract_create(ctx: Context, data: CreateContract) -> dict[str, Any]:
    """Start a contract without a tender. An accepted award starts one by itself."""
    with refusals():
        return shapes.inside(ctx, agreements.create(ctx, data.bill, _given(data, "bill", "place", "person"),
                                                    place=data.place, person=data.person))


@dataclass
class UpdateContract:
    id: UUID
    title: str | None = None
    reference: str | None = None
    description: str | None = None
    vat_rate: str | None = None  # percent, as the next ones
    retention_rate: str | None = None  # of the work done
    retention_limit: str | None = None  # of the contract's sum
    release_rate: str | None = None  # of the retention, at completion
    advance_rate: str | None = None  # of the contract's sum
    recovery_rate: str | None = None  # of the work done; at least the advance's
    damages_per_day: str | None = None
    damages_limit: str | None = None  # of the contract's sum
    payment_days: int | None = None
    defects_days: int | None = None
    remeasured: bool | None = None  # more may be measured than the bill has
    starts_on: date | None = None
    ends_on: date | None = None
    documents: list[UUID] | None = None  # every file it should have; those left out are deleted


@command("contracts.contract.update", permission=WRITE, audiences=MANAGE)
def contract_update(ctx: Context, data: UpdateContract) -> dict[str, Any]:
    """Change a draft."""
    with refusals():
        return shapes.inside(ctx, agreements.change(ctx, data.id, _given(data, "id")))


@command("contracts.contract.remove", permission=WRITE, audiences=MANAGE)
def contract_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete a draft that was never sent and is not from an award."""
    with refusals():
        agreements.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@command("contracts.file.start", permission=WRITE, audiences=MANAGE)
def file_start(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a document. Send the bytes to ``upload``, then name the file on the contract."""
    with refusals():
        file, upload = documents.upload(ctx, ctx.container.id, CONTRACT, data.name, data.content_type, data.size)
    return {"file": file, "upload": upload}


@command("contracts.contract.send", permission=WRITE, audiences=MANAGE)
def contract_send(ctx: Context, data: WithNote) -> dict[str, Any]:
    """Ask the contractor to accept it. Without an award behind it, the place approves it first."""
    with refusals():
        return shapes.inside(ctx, agreements.send(ctx, data.id, data.note))


@command("contracts.contract.take_back", permission=WRITE, audiences=MANAGE)
def contract_take_back(ctx: Context, data: One) -> dict[str, Any]:
    """Back to a draft, until the contractor accepts it."""
    with refusals():
        return shapes.inside(ctx, agreements.take_back(ctx, data.id))


@command("contracts.contract.cancel", permission=WRITE, audiences=MANAGE)
def contract_cancel(ctx: Context, data: WithReason) -> dict[str, Any]:
    """Not go on with it, before it is accepted."""
    with refusals():
        return shapes.inside(ctx, agreements.cancel(ctx, data.id, data.reason))


@dataclass
class Complete:
    id: UUID
    on: date


@command("contracts.contract.complete", permission=CERTIFY, audiences=MANAGE)
def contract_complete(ctx: Context, data: Complete) -> dict[str, Any]:
    """The work is done: the next certificate releases part of the retention, and the defects period starts."""
    with refusals():
        return shapes.inside(ctx, agreements.complete(ctx, data.id, data.on))


@command("contracts.contract.terminate", permission=CERTIFY, audiences=MANAGE)
def contract_terminate(ctx: Context, data: WithReason) -> dict[str, Any]:
    """Stop the work for good, saying why. A final certificate settles what is owed."""
    with refusals():
        return shapes.inside(ctx, agreements.terminate(ctx, data.id, data.reason))


# -- changes --------------------------------------------------------------------------------------------------------
@dataclass
class ProposeChange:
    id: UUID  # the contract
    title: str
    reason: str
    days: int = 0  # added to the time
    new_bill: bool = False  # take the bill as it now stands in boq


@command("contracts.change.propose", permission=WRITE, audiences=MANAGE)
def change_propose(ctx: Context, data: ProposeChange) -> dict[str, Any]:
    """Change the work, the time or both. It counts once the place approved and the contractor agreed."""
    with refusals():
        changes.propose(ctx, data.id, data.title, data.reason, days=data.days, new_bill=data.new_bill)
        return _again(ctx, data.id)


@dataclass
class OneChange:
    id: UUID
    change: UUID


@query("contracts.change.show", permission=READ, audiences=MANAGE)
def change_show(ctx: Context, data: OneChange) -> dict[str, Any]:
    """A change with the bill as it makes it, at the agreed rates."""
    with refusals():
        c = agreements.get(ctx, data.id)
        return shapes.change(c, changes.get(c, data.change))


@command("contracts.change.take_back", permission=WRITE, audiences=MANAGE)
def change_take_back(ctx: Context, data: OneChange) -> dict[str, Any]:
    """Until the contractor answered."""
    with refusals():
        changes.take_back(ctx, data.id, data.change)
        return _again(ctx, data.id)


# -- certificates ---------------------------------------------------------------------------------------------------
@dataclass
class OneCertificate:
    id: UUID  # the contract
    certificate: UUID


def _cert(ctx: Context, data: Any, found: e.Certificate) -> dict[str, Any]:
    return shapes.cert_inside(ctx, agreements.get(ctx, data.id), found)


@query("contracts.certificate.show", permission=READ, audiences=MANAGE)
def certificate_show(ctx: Context, data: OneCertificate) -> dict[str, Any]:
    """The work, what was claimed, and what it comes to: as certified, or as it would be now."""
    with refusals():
        c = agreements.get(ctx, data.id)
        return shapes.cert_inside(ctx, c, certificates.get(c, data.certificate))


@dataclass
class StartCertificate:
    id: UUID
    kind: str = "interim"  # interim, advance or final


@command("contracts.certificate.start", permission=VALUE, audiences=MANAGE)
def certificate_start(ctx: Context, data: StartCertificate) -> dict[str, Any]:
    """Start one without a claim. A claim the contractor has not submitted yet gives way to it."""
    with refusals():
        return _cert(ctx, data, certificates.start(ctx, data.id, data.kind))


@dataclass
class ValueCertificate:
    id: UUID
    certificate: UUID
    quantities: dict[str, Any] | None = None  # line -> done to date, not since last time
    valued_on: date | None = None
    damages: str | None = None  # for lateness, to date; at most ``most_damages``
    deductions: list[Any] | None = None  # {"title", "amount"}, for this certificate; below 0 gives back
    remarks: str | None = None  # the contractor reads them


@command("contracts.certificate.value", permission=VALUE, audiences=MANAGE)
def certificate_value(ctx: Context, data: ValueCertificate) -> dict[str, Any]:
    """Say what is done, and what is taken off. What it comes to is worked out."""
    with refusals():
        return _cert(ctx, data, certificates.value(ctx, data.id, data.certificate,
                                                   _given(data, "id", "certificate")))


@dataclass
class ReturnClaim:
    id: UUID
    certificate: UUID
    reason: str


@command("contracts.certificate.send_back", permission=VALUE, audiences=MANAGE)
def certificate_send_back(ctx: Context, data: ReturnClaim) -> dict[str, Any]:
    """Ask the contractor to put a claim right."""
    with refusals():
        return _cert(ctx, data, certificates.send_back(ctx, data.id, data.certificate, data.reason))


@command("contracts.certificate.remove", permission=VALUE, audiences=MANAGE)
def certificate_remove(ctx: Context, data: OneCertificate) -> dict[str, Any]:
    """Drop one staff started and nobody certified."""
    with refusals():
        certificates.remove(ctx, data.id, data.certificate)
    return {"removed": True}


@dataclass
class Certify:
    id: UUID
    certificate: UUID
    note: str = ""  # for whoever approves


@command("contracts.certificate.certify", permission=CERTIFY, audiences=MANAGE)
def certificate_certify(ctx: Context, data: Certify) -> dict[str, Any]:
    """Put it to the place's approvals; where it needs none, it is certified at once. Then nothing in it changes."""
    with refusals():
        return _cert(ctx, data, certificates.certify(ctx, data.id, data.certificate, data.note))


@command("contracts.certificate.take_back", permission=CERTIFY, audiences=MANAGE)
def certificate_take_back(ctx: Context, data: OneCertificate) -> dict[str, Any]:
    """Change one that waits for approval."""
    with refusals():
        return _cert(ctx, data, certificates.take_back(ctx, data.id, data.certificate))


# -- payments -------------------------------------------------------------------------------------------------------
@dataclass
class RecordPayment:
    id: UUID
    certificate: UUID
    amount: str
    paid_on: date
    kind: str = "money"  # or tax: kept back for the authorities
    method: str = ""
    reference: str = ""


@command("contracts.payment.record", permission=PAY, audiences=MANAGE)
def payment_record(ctx: Context, data: RecordPayment) -> dict[str, Any]:
    """Say what was paid on a certificate. No money moves here."""
    with refusals():
        payments.record(ctx, data.id, data.certificate, _given(data, "id", "certificate"))
        return certificate_show(ctx, OneCertificate(id=data.id, certificate=data.certificate))


@dataclass
class PayOnline:
    id: UUID
    certificate: UUID
    phone: str  # the mobile number that pays, or for a card the payer's email or phone
    amount: str | None = None  # empty: all that is left
    network: str = ""
    method: str = ""  # "card", or empty for mobile money
    name: str = ""
    payer: dict[str, str] = field(default_factory=dict)  # for a card: name, email, phone
    return_url: str = ""  # for a card: where the provider's page sends the payer back


@command("contracts.payment.online", permission=PAY, audiences=MANAGE, limits=ONLINE_LIMIT)
def payment_online(ctx: Context, data: PayOnline) -> dict[str, Any]:
    """Pay the contractor, one payment at a time, for what ``online.methods`` on the certificate names. A mobile payer
    confirms on their phone; a card payer goes to ``next_url``. It is recorded once the money went through: follow it
    with ``contracts.payment.progress``."""
    with refusals():
        return payments.online(ctx, data.id, data.certificate, data.phone, _given(data, "id", "certificate", "phone"))


@dataclass
class Progress:
    id: UUID
    certificate: UUID
    payment: UUID  # as contracts.payment.online answered


@query("contracts.payment.progress", permission=READ, audiences=MANAGE)
def payment_progress(ctx: Context, data: Progress) -> dict[str, Any]:
    """How an online payment is going: ``initiated``, ``verified`` once paid, or ``failed`` with why. ``recorded`` once
    the certificate counts it, a moment after it is paid."""
    with refusals():
        return payments.progress(ctx, data.id, data.certificate, data.payment)


@dataclass
class VoidPayment:
    id: UUID
    payment: UUID
    reason: str


@command("contracts.payment.void", permission=PAY, audiences=MANAGE)
def payment_void(ctx: Context, data: VoidPayment) -> dict[str, Any]:
    """Take back a payment recorded by mistake. It stays on record."""
    with refusals():
        made = payments.void(ctx, data.id, data.payment, data.reason)
        return certificate_show(ctx, OneCertificate(id=data.id, certificate=made.certificate_id))


OPERATIONS = [contract_list, contract_show, contract_create, contract_update, contract_remove, file_start,
              contract_send, contract_take_back, contract_cancel, contract_complete, contract_terminate,
              change_propose, change_show, change_take_back, certificate_show, certificate_start, certificate_value,
              certificate_send_back, certificate_remove, certificate_certify, certificate_take_back, payment_record,
              payment_online, payment_progress, payment_void]
