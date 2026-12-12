"""What surfacing tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("surfacing.listing.published")
class ListingPublished:
    """A listing went live in a space."""

    listing: UUID
    container: UUID
    space: str
    scope: str = ""


@event("surfacing.listing.withdrawn")
class ListingWithdrawn:
    listing: UUID
    container: UUID
    space: str
    scope: str = ""


@event("surfacing.listing.changed")
class ListingChanged:
    """A listing's snapshot or status changed."""

    listing: UUID
    container: UUID
    status: str


@event("surfacing.listing.taken_down")
class ListingTakenDown:
    """A curator took a listing down."""

    listing: UUID
    container: UUID
    reason: str


ALL = [ListingPublished, ListingWithdrawn, ListingChanged, ListingTakenDown]
