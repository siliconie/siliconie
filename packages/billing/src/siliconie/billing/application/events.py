"""Billing's events. Each is emitted in the invoice's place once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("billing.invoice.issued")
class InvoiceIssued:
    """An invoice was issued and got its number."""

    invoice: UUID
    container: UUID
    number: str
    total: str
    currency: str
    customer: UUID | None
    due_date: str
    source_type: str = ""
    source_id: str = ""


@event("billing.invoice.voided")
class InvoiceVoided:
    invoice: UUID
    container: UUID
    number: str
    customer: UUID | None
    reason: str


@event("billing.invoice.paid")
class InvoicePaid:
    """Counted payments now cover the whole invoice. A package that billed something (``source_type`` and
    ``source_id``) may act on it, such as confirming a booking."""

    invoice: UUID
    container: UUID
    number: str
    total: str
    currency: str
    customer: UUID | None
    source_type: str = ""
    source_id: str = ""


@event("billing.payment.changed")
class PaymentChanged:
    """A payment was recorded, reported or moved on (``previous`` is empty for a new one)."""

    payment: UUID
    invoice: UUID
    container: UUID
    number: str
    status: str
    previous: str
    amount: str
    currency: str
    method: str
    customer: UUID | None
    issuer: UUID
    failure: str = ""
    source_type: str = ""  # what the invoice bills, as whoever made it named it
    source_id: str = ""
    payer: UUID | None = None  # who paid or reported it, when they were signed in


@event("billing.instalment.due_soon")
class InstalmentDueSoon:
    instalment: UUID
    invoice: UUID
    container: UUID
    number: str
    label: str
    due_date: str
    outstanding: str
    currency: str
    customer: UUID | None


@event("billing.instalment.overdue")
class InstalmentOverdue:
    instalment: UUID
    invoice: UUID
    container: UUID
    number: str
    label: str
    due_date: str
    outstanding: str
    currency: str
    customer: UUID | None
    issuer: UUID


ALL = [InvoiceIssued, InvoiceVoided, InvoicePaid, PaymentChanged, InstalmentDueSoon, InstalmentOverdue]
