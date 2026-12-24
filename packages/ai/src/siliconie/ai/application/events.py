"""What ai tells other packages. Never the text asked about, nor the answer."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("ai.asked")
class Asked:
    draft: UUID
    container: UUID
    task: str
    status: str
    provider: str


@event("ai.applied")
class Applied:
    draft: UUID
    container: UUID
    subject_kind: str
    subject_id: str


EVENTS = [Asked, Applied]
