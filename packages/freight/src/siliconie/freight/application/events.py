"""What freight tells other packages, once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("freight.booking.changed")
class BookingChanged:
    """A booking was requested, confirmed, rejected, cancelled, or moved on (loaded ... released)."""

    booking: UUID
    carrier: UUID
    shipper: UUID
    status: str
    bill_number: str = ""


EVENTS = [BookingChanged]
