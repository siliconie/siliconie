"""A claim, the evidence for it, and the decision on it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

KINDS = ("identity", "business_registration", "tax_registration", "licence", "permit", "representative",
         "address", "bank_account", "certification", "document", "custom")
METHODS = ("document_review", "registry_lookup", "site_visit", "third_party", "video_call", "other")
SUBMITTED, UNDER_REVIEW, VERIFIED, REJECTED, REVOKED, WITHDRAWN = (
    "submitted", "under_review", "verified", "rejected", "revoked", "withdrawn")
EXPIRED = "expired"  # never kept: a verified claim past its date reads as expired
STATUSES = (SUBMITTED, UNDER_REVIEW, VERIFIED, REJECTED, REVOKED, WITHDRAWN)
OPEN = (SUBMITTED, UNDER_REVIEW)
PASSED, FAILED, NOT_APPLICABLE = "passed", "failed", "not_applicable"
RESULTS = (PASSED, FAILED, NOT_APPLICABLE)
MOST_EVIDENCE = 20
MOST_CHECKS = 30
REMIND_DAYS = 30

NEXT = {
    SUBMITTED: (UNDER_REVIEW, VERIFIED, REJECTED, WITHDRAWN),
    UNDER_REVIEW: (VERIFIED, REJECTED),
    VERIFIED: (REVOKED,),
    REJECTED: (SUBMITTED,),
    REVOKED: (),
    WITHDRAWN: (),
}


@dataclass
class Claim:
    id: UUID
    container_id: UUID  # the place it is about; for a person's own, the platform's root
    own: bool  # a person's claim about themself
    person_id: UUID | None  # whose, for their own
    kind: str
    title: str
    details: dict[str, Any] = field(default_factory=dict)  # what is claimed: numbers, issuer, holder; never public
    status: str = SUBMITTED
    submitted_by: UUID | None = None
    submitted_at: datetime | None = None
    reviewer_id: UUID | None = None
    review_started_at: datetime | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    note: str = ""  # why it was decided so
    checks: list[dict[str, Any]] = field(default_factory=list)
    method: str = ""
    valid_until: datetime | None = None
    revoked_reason: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def standing(self, now: datetime) -> str:
        if self.status == VERIFIED and self.valid_until is not None and self.valid_until <= now:
            return EXPIRED
        return self.status

    def counts(self, now: datetime) -> bool:
        return self.standing(now) == VERIFIED


@dataclass
class Evidence:
    id: UUID
    claim_id: UUID
    file_id: UUID
    label: str = ""
    added_by: UUID | None = None
    added_at: datetime | None = None
