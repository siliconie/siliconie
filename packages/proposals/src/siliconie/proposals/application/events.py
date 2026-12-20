"""What proposals tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("proposals.proposal.changed")
class ProposalChanged:
    """``what`` happened: ``sent``, ``returned`` (a reviewer asked for changes), ``unsigned`` (returned because
    somebody who had to agree did not; they were told by whoever asked them), ``accepted``, ``partly`` (some was taken,
    the rest is still open), ``refused``, ``withdrawn`` or ``replaced``. A draft is nobody's news."""

    proposal: UUID
    repository: UUID
    container: UUID
    kind: str  # of the repository
    number: int
    what: str
    status: str
    author: UUID | None
    by: UUID | None
    revision: UUID | None = None  # the target's, when work was taken


EVENTS = [ProposalChanged]
