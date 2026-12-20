"""What proposals keeps.

    draft --send--> open <--send-- returned        a live proposal's work is its branch, saved to like any other
                     |  \\--changes asked--^
                     +--accept--> accepted         taking only a part leaves it open for the rest
                     +--refuse--> refused          a draft too: somebody may have left it behind
                     +--replace-> replaced         by another proposal
    any live one --withdraw--> withdrawn
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

PROPOSAL = "proposals.proposal"  # the type other packages know them by

DRAFT, OPEN, RETURNED = "draft", "open", "returned"
ACCEPTED, REFUSED, WITHDRAWN, REPLACED = "accepted", "refused", "withdrawn", "replaced"
LIVE = (DRAFT, OPEN, RETURNED)
STATUSES = (*LIVE, ACCEPTED, REFUSED, WITHDRAWN, REPLACED)

GOOD, CHANGES = "good", "changes"
AUTHOR, REVIEWER, ACCEPTOR = "author", "reviewer", "acceptor"

MAX_TITLE, MAX_DESCRIPTION, MAX_NOTE = 200, 20_000, 5000


@dataclass
class Proposal:
    id: UUID
    repository_id: UUID
    container_id: UUID
    kind: str  # of the repository
    number: int  # in the repository
    title: str
    source_id: UUID  # the branch with the work
    target_id: UUID  # the branch it is for
    description: str = ""
    status: str = DRAFT
    made_branch: bool = False  # the source was started for it, and is closed with it
    sent_head: UUID | None = None  # the source's latest revision when it was last sent
    sent_at: datetime | None = None
    author_id: UUID | None = None
    note: str = ""  # why it was decided
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    replaced_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def live(self) -> bool:
        return self.status in LIVE


@dataclass
class Review:
    id: UUID
    proposal_id: UUID
    verdict: str
    head_id: UUID  # the source's latest revision, as the reviewer saw it
    note: str = ""
    person_id: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Acceptance:
    """One time work was taken in."""

    id: UUID
    proposal_id: UUID
    repository_id: UUID
    revision_id: UUID  # the target's, with the work in it
    whole: bool  # False: some of it was left
    note: str = ""
    person_id: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Credit:
    """Who had a part in a revision that came from a proposal. It says who did what, not who owns it."""

    id: UUID
    repository_id: UUID
    proposal_id: UUID
    revision_id: UUID
    role: str
    person_id: UUID | None = None
    created_at: datetime | None = None
