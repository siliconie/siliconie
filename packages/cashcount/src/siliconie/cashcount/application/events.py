"""What cash counts tell other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("cashcount.sheet.submitted")
class Submitted:
    sheet: UUID
    container: UUID
    number: str
    total: str


@event("cashcount.sheet.returned")
class Returned:
    sheet: UUID
    container: UUID
    number: str
    counter: UUID | None
    reason: str


@event("cashcount.sheet.signed_off")
class SignedOff:
    sheet: UUID
    container: UUID
    number: str
    total: str
    currency: str


@event("cashcount.sheet.voided")
class Voided:
    sheet: UUID
    container: UUID
    number: str
    reason: str


EVENTS = [Submitted, Returned, SignedOff, Voided]
