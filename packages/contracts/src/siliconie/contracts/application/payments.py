"""What was paid on certificates: as staff record it, or online to the contractor's place. Once a certificate is
invoiced for paying online, what is recorded by hand counts on the invoice too, so nothing is paid twice."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import agreements, certificates, people
from .events import PaymentRecorded, PaymentVoided
from .ports import Billing, as_uuid, billing, day_of, now, store, today


def record(ctx: Context, contract_id: Any, certificate_id: Any, given: dict[str, Any]) -> e.Payment:
    """Money sent, or tax kept back for the authorities, up to what the certificate comes to."""
    c = agreements.get(ctx, contract_id, *e.SIGNED, lock=True)
    people.impartial(ctx, c)
    cert = certificates.get(c, certificate_id, e.CERTIFIED)
    if given["kind"] not in (e.MONEY, e.TAX):
        raise Rejected("kind", "invalid_contract_choice")
    made = e.Payment(id=new_id(), contract_id=c.id, certificate_id=cert.id, kind=given["kind"],
                     amount=rules.money(given["amount"], "amount"), paid_on=given["paid_on"],
                     method=rules.text(given["method"], "method", 60),
                     reference=rules.text(given["reference"], "reference", 120), recorded_by=ctx.actor.id,
                     created_at=now())
    assert cert.certified_at
    if not day_of(c.container_id, cert.certified_at) <= made.paid_on <= today(c.container_id):
        raise Rejected("paid_on", "contract_day_wrong")
    if cert.paid + made.amount > cert.payable:
        raise Rejected("amount", "contract_paid_too_much")
    through = billing()
    if cert.invoice_id is not None and through is not None:
        made.billed_id = through.settle(c, cert.invoice_id, made)
    _count(ctx, c, cert, made)
    return made


def _count(ctx: Context, c: e.Contract, cert: e.Certificate, made: e.Payment) -> None:
    cert.paid += made.amount
    store().payments.add(made)
    store().certificates.save(cert)
    ctx.emit(PaymentRecorded(payment=made.id, certificate=cert.id, contract=c.id, container=c.container_id,
                             amount=made.amount, kind=made.kind))


def void(ctx: Context, contract_id: Any, payment_id: Any, reason: str) -> e.Payment:
    """Recorded by mistake. It stays on record, and no longer counts."""
    c = agreements.get(ctx, contract_id, lock=True)
    people.impartial(ctx, c)
    made = store().payments.get(as_uuid(payment_id, "no_such_contract_payment"))
    if made is None or made.contract_id != c.id:
        raise Refused("no_such_contract_payment")
    if made.voided_at is not None:
        raise Refused("contract_payment_void")
    if made.online:
        raise Refused("contract_payment_online")
    made.void_reason = rules.text(reason, "reason", 1000, required=True)
    made.voided_by, made.voided_at = ctx.actor.id, now()
    cert = certificates.get(c, made.certificate_id)
    through = billing()
    if made.billed_id is not None and through is not None:
        through.unsettle(c, made.billed_id, made.void_reason)
    cert.paid -= made.amount
    store().payments.save(made)
    store().certificates.save(cert)
    ctx.emit(PaymentVoided(payment=made.id, certificate=cert.id, contract=c.id, container=c.container_id,
                           amount=made.amount))
    return made


# -- online ---------------------------------------------------------------------------------------------------------
def methods(c: e.Contract, cert: e.Certificate) -> list[str]:
    """How the rest of a certificate can be paid online now. Only a place can be paid so, not a person."""
    through = billing()
    if through is None or c.place_id is None or cert.status != e.CERTIFIED or cert.paid >= cert.payable:
        return []
    return through.methods(c)


def waiting(cert: e.Certificate) -> bool:
    """Whether an online payment on it has not ended yet."""
    through = billing()
    return cert.invoice_id is not None and through is not None and through.waiting(cert.invoice_id)


def online(ctx: Context, contract_id: Any, certificate_id: Any, phone: str, given: dict[str, Any]) -> dict[str, Any]:
    """Start paying a certificate, or part of it. It is recorded once the money went through."""
    c = agreements.get(ctx, contract_id, *e.SIGNED, lock=True)
    people.impartial(ctx, c)
    cert = certificates.get(c, certificate_id, e.CERTIFIED)
    if cert.paid >= cert.payable:
        raise Refused("contract_paid_up")
    if (given.get("method") or "mobile_money") not in methods(c, cert):
        raise Refused("contract_not_online")
    through = _through()
    if given.get("amount") is not None:
        given["amount"] = rules.money(given["amount"], "amount")
        if cert.paid + given["amount"] > cert.payable:
            raise Rejected("amount", "contract_paid_too_much")
    if cert.invoice_id is None:
        _invoice(through, c, cert)
    assert cert.invoice_id is not None
    return through.pay(c, cert.invoice_id, phone, ctx.actor.id, **given)


def _invoice(through: Billing, c: e.Contract, cert: e.Certificate) -> None:
    """Invoice all that was certified, then count what was paid on it before."""
    cert.invoice_id = through.invoice(c, cert)
    store().certificates.save(cert)
    for made in store().payments.of(c.id):
        if made.certificate_id == cert.id and made.voided_at is None:
            made.billed_id = through.settle(c, cert.invoice_id, made)
            store().payments.save(made)


def progress(ctx: Context, contract_id: Any, certificate_id: Any, payment_id: Any) -> dict[str, Any]:
    """How an online payment is going."""
    c = agreements.get(ctx, contract_id)
    cert = certificates.get(c, certificate_id)
    if cert.invoice_id is None:
        raise Refused("no_such_contract_payment")
    key = as_uuid(payment_id, "no_such_contract_payment")
    return {**_through().payment(c, cert.invoice_id, key), "recorded": store().payments.billed(key) is not None}


def _through() -> Billing:
    found = billing()
    if found is None:
        raise Refused("contract_not_online")
    return found


def arrived(ctx: Context, certificate_id: UUID, billed_id: UUID, amount: Decimal, reference: str,
            payer: UUID | None) -> None:
    """Money paid online went through. It is recorded whatever happened to the contract meanwhile, and once."""
    cert = store().certificates.get(certificate_id)
    c = store().contracts.locked(cert.contract_id) if cert is not None else None
    cert = store().certificates.get(certificate_id)  # as it is now that the contract is held
    if cert is None or c is None or store().payments.billed(billed_id) is not None:
        return
    _count(ctx, c, cert, e.Payment(
        id=new_id(), contract_id=c.id, certificate_id=cert.id, amount=amount, paid_on=today(c.container_id),
        reference=reference, recorded_by=payer, billed_id=billed_id, online=True, created_at=now()))
