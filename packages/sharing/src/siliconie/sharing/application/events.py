"""What sharing tells other packages. Never the token."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from siliconie.kernel import event


@event("sharing.share.made")
class ShareMade:
    share: UUID
    container: UUID
    subject_type: str
    subject_id: str
    ends_at: datetime
    by: UUID | None


@event("sharing.share.revoked")
class ShareRevoked:
    share: UUID
    container: UUID
    subject_type: str
    subject_id: str
    made_by: UUID | None
    by: UUID | None


EVENTS = [ShareMade, ShareRevoked]
