"""What subscriptions are made of.

A place defines **plans**, grouped in **categories**. A plan may carry **parameters**: limits and entitlements such
as "10,000 API calls a period". A person's **subscription** to a plan copies the plan's parameters when it starts,
as its **usage**, so later changes to the plan reach only new subscribers.

Money: what a person pays a place for its plans first lands in their **credit** with that place, in the plan's
currency, and each period's **charge** is taken from that credit. A **checkout** asks them to pay what their credit
does not cover, then completes what they asked for: a subscription, a period that is due, or plain credit.

A subscription only answers whether it grants access right now; what follows from that is for whoever asks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0")

# plans and categories
ACTIVE, ARCHIVED = "active", "archived"
INTERVALS = ("day", "week", "month", "year")
LABELS = ("recommended", "featured", "popular", "best_value", "new", "limited", "enterprise", "free")
MAX_LABELS = 4
# members: only the place's members see and take it; code: nobody does, for only a code gives it
VISIBILITIES = ("members", "public", "code")

# subscriptions
TRIALING, LIVE_ACTIVE, PAST_DUE, CANCELED = "trialing", "active", "past_due", "canceled"
STATUSES = (TRIALING, LIVE_ACTIVE, PAST_DUE, CANCELED)
LIVE = (TRIALING, LIVE_ACTIVE, PAST_DUE)
SOURCES = ("checkout", "credit", "code", "pay_for_me", "free")
CANCEL_REASONS = ("by_subscriber", "by_manager", "period_end", "payment_failed")

# parameters
VALUE_TYPES = ("number", "boolean", "text")
ENFORCEMENTS = ("hard", "soft")
RESETS = ("never", "period")

# credit
TOPUP, CHARGE, GRANT, PFM, PURCHASE = "topup", "charge", "grant", "pay_for_me", "purchase"
ENTRY_KINDS = (TOPUP, CHARGE, GRANT, PFM, PURCHASE)  # purchase: paid through a commerce order

# checkouts
SUBSCRIBE, RENEWAL, CREDIT = "subscribe", "renewal", "credit"
CHECKOUT_KINDS = (SUBSCRIBE, RENEWAL, CREDIT)
WAITING, DONE, FAILED = "waiting", "done", "failed"


@dataclass
class Category:
    id: UUID
    container_id: UUID
    code: str
    name: str
    description: str = ""
    position: int = 0
    status: str = ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Plan:
    id: UUID
    container_id: UUID
    code: str  # unique in its place, such as "basic"
    name: str
    price: Decimal  # each period; 0 for a free plan
    currency: str
    interval: str = "month"
    every: int = 1  # a period is ``every`` intervals, such as 3 months
    trial_days: int = 0
    description: str = ""
    features: list[str] = field(default_factory=list)  # what you get: "5 templates"
    benefits: list[str] = field(default_factory=list)  # why it matters
    status: str = ACTIVE
    category_id: UUID | None = None
    labels: list[str] = field(default_factory=list)
    badge: str = ""  # the label's words, overridden: "Best for schools"
    kind: str = ""  # a tag other packages ask for, such as "gateway_api"
    position: int = 0
    visibility: str = "members"
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def free(self) -> bool:
        return self.price <= ZERO


@dataclass
class Parameter:
    """A limit or an entitlement on a plan. ``number`` parameters are metered; ``boolean`` and ``text`` ones are
    plain entitlements. ``limit``: a number's cap (none: unlimited, still counted), a boolean's value, or a text."""

    id: UUID
    plan_id: UUID
    key: str  # such as api_calls: stable, for code
    name: str
    value_type: str = "number"
    limit: int | bool | str | None = None
    unit: str = ""  # calls, seats, MB
    description: str = ""
    enforcement: str = "hard"  # hard: refuse past the limit; soft: allow, and say it is exceeded
    reset: str = "never"  # never: a running total; period: back to 0 each period
    position: int = 0


@dataclass
class Subscription:
    id: UUID
    container_id: UUID  # the plan's place
    plan_id: UUID
    subscriber: UUID  # a person
    currency: str
    status: str = TRIALING
    source: str = "checkout"
    period_start: datetime | None = None
    period_end: datetime | None = None
    next_billing_at: datetime | None = None
    failed_count: int = 0  # charges failed in a row; back to 0 on any success
    cancel_at_period_end: bool = False
    canceled_at: datetime | None = None
    cancel_reason: str = ""
    pay_phone: str = ""  # the mobile number that paid it: asked to pay again when its credit falls short
    pay_network: str = ""
    ends_on: date | None = None  # for one given by a code: it ends then, never charged
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def grants_access(self) -> bool:
        """Past due still grants access: a failed charge starts a grace period. Only canceled means no."""
        return self.status in LIVE


@dataclass
class Usage:
    """A subscription's copy of one of its plan's parameters, with what was used of it."""

    id: UUID
    subscription_id: UUID
    key: str
    name: str
    value_type: str = "number"
    limit: int | bool | str | None = None
    unit: str = ""
    enforcement: str = "hard"
    reset: str = "never"
    used: int = 0
    period_start: datetime | None = None  # the period ``used`` counts in, for one that resets


@dataclass(frozen=True)
class Decision:
    """Whether ``amount`` more of ``key`` may be used now. A soft limit allows it and says it is ``exceeded``."""

    key: str
    allowed: bool
    exceeded: bool
    enforcement: str
    amount: int
    used_before: int
    used_after: int
    limit: int | None
    remaining: int | None  # after this use, at least 0; none when unlimited


@dataclass
class Entry:
    """A change to a person's credit with a place: a top-up or gift adds, a charge takes. ``reference`` makes each
    one happen once, such as a charge for one subscription's one period."""

    id: UUID
    container_id: UUID
    person: UUID
    currency: str
    amount: Decimal  # positive adds, negative takes
    kind: str
    reference: str
    subscription_id: UUID | None = None
    plan_id: UUID | None = None
    period_start: datetime | None = None
    note: str = ""
    created_at: datetime | None = None


@dataclass
class Checkout:
    id: UUID
    container_id: UUID
    kind: str
    person: UUID
    amount: Decimal  # what is asked of the payer
    currency: str
    plan_id: UUID | None = None
    subscription_id: UUID | None = None  # the one it pays, or the one it made
    payment_id: UUID | None = None
    state: str = WAITING
    detail: str = ""  # why it failed
    phone: str = ""
    network: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Action:
    """Something a manager did to a subscription, kept as its history."""

    id: UUID
    container_id: UUID
    subscription_id: UUID
    actor: UUID | None
    action: str  # cancel, cancel_at_period_end, resume, grant_days, retry, note
    detail: dict = field(default_factory=dict)
    note: str = ""
    created_at: datetime | None = None


@dataclass
class Code:
    """A code a place hands out that gives a plan, without charge, until ``ends_on``."""

    id: UUID
    container_id: UUID
    code: str
    plan_id: UUID
    ends_on: date
    starts_on: date | None = None  # before it, the code cannot be used yet
    max_uses: int | None = None
    uses: int = 0
    active: bool = True
    note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Redemption:
    id: UUID
    code_id: UUID
    container_id: UUID
    person: UUID
    subscription_id: UUID
    created_at: datetime | None = None
