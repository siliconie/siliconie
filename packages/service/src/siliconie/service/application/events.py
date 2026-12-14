"""What service tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("service.key.issued")
class KeyIssued:
    account: UUID
    key: UUID


@event("service.key.revoked")
class KeyRevoked:
    account: UUID
    key: UUID


ALL = [KeyIssued, KeyRevoked]
