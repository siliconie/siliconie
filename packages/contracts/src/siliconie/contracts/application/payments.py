"""What was paid on certificates, as staff record it."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import agreements, certificates, people
from .events import PaymentRecorded, PaymentVoided
from .ports import as_uuid, day_of, now, store, today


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
    cert.paid += made.amount
    store().payments.add(made)
    store().certificates.save(cert)
    ctx.emit(PaymentRecorded(payment=made.id, certificate=cert.id, contract=c.id, container=c.container_id,
                             amount=made.amount, kind=made.kind))
    return made


def void(ctx: Context, contract_id: Any, payment_id: Any, reason: str) -> e.Payment:
    """Recorded by mistake. It stays on record, and no longer counts."""
    c = agreements.get(ctx, contract_id, lock=True)
    people.impartial(ctx, c)
    made = store().payments.get(as_uuid(payment_id, "no_such_contract_payment"))
    if made is None or made.contract_id != c.id:
        raise Refused("no_such_contract_payment")
    if made.voided_at is not None:
        raise Refused("contract_payment_void")
    made.void_reason = rules.text(reason, "reason", 1000, required=True)
    made.voided_by, made.voided_at = ctx.actor.id, now()
    cert = certificates.get(c, made.certificate_id)
    cert.paid -= made.amount
    store().payments.save(made)
    store().certificates.save(cert)
    ctx.emit(PaymentVoided(payment=made.id, certificate=cert.id, contract=c.id, container=c.container_id,
                           amount=made.amount))
    return made
