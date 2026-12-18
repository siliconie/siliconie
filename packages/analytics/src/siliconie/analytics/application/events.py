"""What analytics tells other packages."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from siliconie.kernel import event


@event("analytics.consent.changed")
@dataclass(frozen=True)
class ConsentChanged:
    """A person chose how much analytics may keep about them."""

    person: UUID
    level: str


EVENTS = [ConsentChanged]
