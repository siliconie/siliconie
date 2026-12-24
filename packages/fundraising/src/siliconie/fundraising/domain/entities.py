"""What a campaign is: money asked for toward a goal by a date, the gifts given to it, the updates told to givers,
and milestones saying what the money goes to and when it was spent."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

DRAFT, LIVE, CLOSED, CANCELLED = "draft", "live", "closed", "cancelled"
STATUSES = (DRAFT, LIVE, CLOSED, CANCELLED)
PLACE, EVERYONE = "place", "everyone"
VISIBILITIES = (PLACE, EVERYONE)
PENDING, RECEIVED, FAILED, REFUNDED = "pending", "received", "failed", "refunded"
GIFT_STATUSES = (PENDING, RECEIVED, FAILED, REFUNDED)
ONLINE, CASH, BANK, OTHER = "online", "cash", "bank", "other"  # how a gift came
WAYS = (ONLINE, CASH, BANK, OTHER)
PLANNED, SPENT = "planned", "spent"
MOST_MILESTONES, MOST_SUGGESTED = 20, 6


@dataclass
class Campaign:
    id: UUID
    container_id: UUID
    title: str
    story: str = ""
    goal: Decimal = Decimal("0")
    currency: str = "TZS"
    ends_at: datetime | None = None
    visibility: str = PLACE
    status: str = DRAFT
    minimum: Decimal = Decimal("0")  # the smallest gift taken online
    suggested: list[str] = field(default_factory=list)  # amounts offered as buttons
    show_amounts: bool = False  # the donor wall shows how much each public giver gave
    raised: Decimal = Decimal("0")
    givers: int = 0
    reason: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    launched_at: datetime | None = None
    closed_at: datetime | None = None
    goal_reached_at: datetime | None = None


@dataclass
class Gift:
    id: UUID
    container_id: UUID
    campaign_id: UUID
    amount: Decimal
    currency: str
    person_id: UUID | None = None
    name: str = ""  # who gave it, as recorded by staff or the name a giver wants shown
    public: bool = False  # the giver agreed to be named on the wall
    message: str = ""  # shown on the wall when public
    way: str = ONLINE
    reference: str = ""  # a receipt or bank reference, for gifts recorded by hand
    status: str = PENDING
    payment_id: UUID | None = None
    recorded_by: UUID | None = None
    created_at: datetime | None = None
    received_at: datetime | None = None


@dataclass
class Update:
    id: UUID
    campaign_id: UUID
    title: str
    body: str
    by: UUID | None
    at: datetime


@dataclass
class Milestone:
    id: UUID
    campaign_id: UUID
    title: str
    amount: Decimal
    position: int = 0
    status: str = PLANNED
    note: str = ""  # what was done with the money
    spent_at: datetime | None = None
    spent_by: UUID | None = None
