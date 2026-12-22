"""What employment tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("employment.hired")
class Hired:
    employee: UUID
    employment: UUID
    person: UUID
    container: UUID
    position: UUID


@event("employment.moved")
class Moved:
    employee: UUID
    employment: UUID
    person: UUID
    container: UUID
    position: UUID
    was: UUID


@event("employment.ended")
class Ended:
    """An employment ended; ``left`` when the person has no other here."""

    employee: UUID
    employment: UUID
    person: UUID
    container: UUID
    reason: str
    left: bool


@event("employment.warning.issued")
class WarningIssued:
    warning: UUID
    employee: UUID
    person: UUID
    container: UUID
    level: str


@event("employment.contract.ending")
class ContractEnding:
    """A contract ends soon: told to the employment's manager, where notifications is installed."""

    contract: UUID
    employment: UUID
    container: UUID
    manager: UUID | None
    person: UUID
    end_on: str


EVENTS = [Hired, Moved, Ended, WarningIssued, ContractEnding]
