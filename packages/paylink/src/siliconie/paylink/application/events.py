"""PayLink's events."""
from uuid import UUID

from siliconie.kernel import event


@event("paylink.request.funded")
class RequestFunded:
    """A Pay For Me request met its goal: what it collected went to the place, and its link counted one use, or
    the form answer it paid for was marked paid. A request another package started names its ``purpose``."""

    request: UUID
    container: UUID
    link: UUID | None
    amount: str  # what it collected, such as "15000.00"
    currency: str
    requester: UUID
    answer: UUID | None = None
    purpose: str = ""  # for a request another package started: its purpose and reference
    reference: str = ""


@event("paylink.request.closed")
class RequestClosed:
    """A Pay For Me request closed without its goal: it expired or was called off, and what was paid towards it is
    being given back. Only for requests another package started, which it names by ``purpose`` and ``reference``."""

    request: UUID
    container: UUID
    requester: UUID
    state: str  # "expired" or "cancelled"
    reason: str
    purpose: str
    reference: str


ALL = [RequestFunded, RequestClosed]
