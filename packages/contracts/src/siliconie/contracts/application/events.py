"""What contracts tells other packages. Every event names the contract and the place that has the work done."""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from siliconie.kernel import event


@event("contracts.contract.drafted")
class ContractDrafted:
    """Made from an award: somebody is to fill in the terms."""

    contract: UUID
    container: UUID


@event("contracts.contract.sent")
class ContractSent:
    contract: UUID
    container: UUID


@event("contracts.contract.signed")
class ContractSigned:
    contract: UUID
    container: UUID


@event("contracts.contract.sent_back")
class ContractSentBack:
    """The contractor did not accept it; the reason is on the contract."""

    contract: UUID
    container: UUID


@event("contracts.contract.completed")
class ContractCompleted:
    contract: UUID
    container: UUID


@event("contracts.contract.ended")
class ContractEnded:
    """``status`` is cancelled, terminated or closed."""

    contract: UUID
    container: UUID
    status: str


@event("contracts.contract.day")
class ContractDay:
    """``what`` is due today: ``end`` of the work, or the ``defects`` period is over."""

    contract: UUID
    container: UUID
    what: str


@event("contracts.change.offered")
class ChangeOffered:
    """Approved: the contractor is to answer."""

    change: UUID
    contract: UUID
    container: UUID


@event("contracts.change.answered")
class ChangeAnswered:
    change: UUID
    contract: UUID
    container: UUID
    agreed: bool


@event("contracts.certificate.claimed")
class CertificateClaimed:
    certificate: UUID
    contract: UUID
    container: UUID


@event("contracts.certificate.returned")
class CertificateReturned:
    certificate: UUID
    contract: UUID
    container: UUID


@event("contracts.certificate.certified")
class CertificateCertified:
    certificate: UUID
    contract: UUID
    container: UUID
    due: Decimal
    vat: Decimal
    payable: Decimal
    currency: str


@event("contracts.certificate.due")
class CertificateDue:
    """It is to be paid today, and is not yet."""

    certificate: UUID
    contract: UUID
    container: UUID


@event("contracts.payment.recorded")
class PaymentRecorded:
    payment: UUID
    certificate: UUID
    contract: UUID
    container: UUID
    amount: Decimal
    kind: str


@event("contracts.payment.voided")
class PaymentVoided:
    payment: UUID
    certificate: UUID
    contract: UUID
    container: UUID
    amount: Decimal


EVENTS = [ContractDrafted, ContractSent, ContractSigned, ContractSentBack, ContractCompleted, ContractEnded,
          ContractDay, ChangeOffered, ChangeAnswered, CertificateClaimed, CertificateReturned, CertificateCertified,
          CertificateDue, PaymentRecorded, PaymentVoided]
