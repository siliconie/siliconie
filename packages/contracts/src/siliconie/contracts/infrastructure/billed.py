"""Paying certificates online, where billing is installed: the contractor's place invoices the place that has the work
done, and is paid through its own payment providers. Contracts keeps the invoice's payments, so billing's staff
screens leave it alone."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin
from siliconie.kernel.isolation import system_context

from siliconie.billing.interface import api as invoices

from ..application import payments
from ..application.ports import CERTIFICATE, Billing, morning, today
from ..domain import entities as e


@plugin("billing", default=True)
class ThroughBilling(Billing):
    def methods(self, c: e.Contract) -> list[str]:
        with _contractor(c) as there:
            return [m for m in invoices.methods(there, c.currency) if m in ("mobile_money", "card")]

    def invoice(self, c: e.Contract, cert: e.Certificate) -> UUID:
        found = e.Statement.read(cert.statement)
        given = {"currency": c.currency, "customer_place": c.container_id, "source_type": CERTIFICATE,
                 "source_id": str(cert.id), "managed": True,
                 "lines": [{"description": f"{c.title[:250]}: certificate {cert.number}", "quantity": "1",
                            "unit_price": str(found.due), "tax_rate": str(c.vat_rate)}]}
        if cert.due_on is not None and cert.due_on > today(c.container_id):
            given["due_date"] = cert.due_on
        with _contractor(c) as there:
            made = invoices.bill(there, given)
        assert Decimal(made["total"]) == cert.payable
        return UUID(str(made["id"]))

    def pay(self, c: e.Contract, invoice_id: UUID, phone: str, person: UUID, **given: Any) -> dict[str, Any]:
        with _contractor(c) as there:
            return _shown(invoices.pay(there, invoice_id, phone, person=person, **given))

    def payment(self, c: e.Contract, invoice_id: UUID, payment_id: UUID) -> dict[str, Any]:
        with _contractor(c) as there:
            return _shown(invoices.payment(there, invoice_id, payment_id))

    def settle(self, c: e.Contract, invoice_id: UUID, made: e.Payment) -> UUID:
        with _contractor(c) as there:
            return invoices.settle(there, invoice_id, made.amount, "other", reference=made.reference,
                                   note="Tax kept back" if made.kind == e.TAX else made.method,
                                   received_at=morning(c.container_id, made.paid_on))

    def unsettle(self, c: e.Contract, payment_id: UUID, reason: str) -> None:
        with _contractor(c) as there:
            invoices.unsettle(there, payment_id, reason)

    def waiting(self, invoice_id: UUID) -> bool:
        return invoices.waiting(invoice_id)


def _contractor(c: e.Contract) -> Any:
    assert c.place_id is not None
    return system_context(c.place_id)


def _shown(p: dict[str, Any]) -> dict[str, Any]:
    """Billing's payment, without what only the contractor needs."""
    return {"payment": p["id"], "amount": p["amount"], "status": p["status"], "failure": p.get("failure") or "",
            "next_url": p.get("next_url")}


@on("billing.payment.changed")
def changed(ctx: Context, event: Any) -> None:
    if event.source_type == CERTIFICATE and event.method == "online" and event.status == "verified":
        payments.arrived(ctx, UUID(event.source_id), event.payment, Decimal(event.amount), event.number, event.payer)


PLUGINS = [ThroughBilling]
LISTENERS = [changed]
