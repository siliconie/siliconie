"""What claims tells other packages, once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("claims.claim.filed")
class ClaimFiled:
    claim: UUID
    place: UUID  # the place it is against
    subject_type: str
    subject_id: str


@event("claims.claim.decided")
class ClaimDecided:
    """The place approved (``amount``, maybe less than asked) or rejected a claim. The subject's package acts on
    it: logistics records what the carrier owes a shop through settlement."""

    claim: UUID
    place: UUID
    subject_type: str
    subject_id: str
    approved: bool
    amount: str
    currency: str
    claimant_person: UUID | None = None
    claimant_place: UUID | None = None


@event("claims.claim.paid")
class ClaimPaid:
    """The place paid a person the claim it approved."""

    claim: UUID
    place: UUID
    claimant_person: UUID
    amount: str
    currency: str


EVENTS = [ClaimFiled, ClaimDecided, ClaimPaid]
