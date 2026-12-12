"""Pay For Me: a person asks others to pay a payment link for them, or the payment a form's pay question asked of
them, and anyone with the request's address chips in until the goal is met.

A request is a goal: the link's amount (or, for an open link, an amount the requester chooses within the link's
limits), by a deadline. Each contribution is a real charge of the payments package. While the platform holds the
place's money, what the contributions bring in is set aside in an escrow of the request's own, so the place
cannot pay it out before the goal is met. When it is met the request is ``funded``: the money goes to the place,
the link counts one use, and ``paylink.request.funded`` is raised. When the request expires or its requester
cancels it, every contribution is refunded.

A chain of sharing: someone may open a *share* of an open request, a request of its own that covers part of the
other's goal and closes before it. When a share is funded it counts as one contribution on the request it shares;
if that request has closed by then, or closes later without being funded, the share's contributions are refunded.
How deep shares may go, and how many one request may have, is policy.

A contribution that comes in after its request left ``open`` is *late*: it never counts towards the goal. If the
request was funded, the place keeps it; otherwise it is refunded.

The place sets the policy; a requester may only make it stricter for their own request, and only where the place
allows it. Amounts are decimals with two places.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from .errors import Refused, Rejected

OPEN, FUNDED, EXPIRED, CANCELLED = "open", "funded", "expired", "cancelled"
STATES = (OPEN, FUNDED, EXPIRED, CANCELLED)
# pending: its payment is awaited; held: paid, waiting for the goal; released: gone to the place; refunding,
# refunded, refund_failed: being given back; failed: its payment failed.
PENDING, HELD, RELEASED, FAILED = "pending", "held", "released", "failed"
REFUNDING, REFUNDED, REFUND_FAILED = "refunding", "refunded", "refund_failed"
COUNTED = (HELD, RELEASED)  # paid, and counting towards a goal
ZERO, CENT = Decimal("0"), Decimal("0.01")
TEXT_MAX = 500


@dataclass
class Request:
    id: UUID
    container_id: UUID
    link_id: UUID | None  # the payment link it pays; none for a form's answer
    slug: str
    title: str
    currency: str
    target: Decimal
    requester: UUID
    state: str = OPEN
    collected: Decimal = ZERO  # what counted contributions brought, towards the goal and beyond it
    contributors: int = 0
    message: str = ""  # the requester's note on the public page, plain text
    show_contributors: bool = True
    limits: dict = field(default_factory=dict)  # stricter limits the requester chose
    parent_id: UUID | None = None  # for a share: the request it covers part of
    depth: int = 0
    expires_at: datetime | None = None
    reason: str = ""  # why it closed without being funded
    funded_at: datetime | None = None
    closed_at: datetime | None = None
    created_at: datetime | None = None
    answer_id: UUID | None = None  # the form answer whose payment it makes, instead of a link
    purpose: str = ""  # or what another package asked to have paid, such as subscriptions.plan
    reference: str = ""  # that package's own reference for it

    @property
    def escrow(self) -> str:
        return f"paylink.pfm:{self.id.hex}"


@dataclass
class Contribution:
    id: UUID
    request_id: UUID
    container_id: UUID
    amount: Decimal
    currency: str
    status: str = PENDING
    payment_id: UUID | None = None
    held: Decimal = ZERO  # what was set aside for it in escrow; nothing when the platform does not hold the money
    person: UUID | None = None  # who paid, when they were signed in
    name: str = ""
    message: str = ""
    anonymous: bool = False  # hidden on the public page; the requester still sees who paid
    late: bool = False
    share_id: UUID | None = None  # for a share that was funded: the share; it has no payment of its own
    reserved_until: datetime | None = None
    detail: str = ""
    created_at: datetime | None = None
    settled_at: datetime | None = None


@dataclass(frozen=True)
class Policy:
    enabled: bool = False
    guests: bool = True
    requester_limits: bool = False
    over_target: bool = False
    expiry_hours: int = 72
    max_expiry_hours: int = 168
    min_contribution: Decimal = Decimal("1000")
    max_contributors: int = 0  # 0: no limit
    open_per_person: int = 3
    hold_minutes: int = 10
    share_depth: int = 1  # 0: no shares
    shares_per_request: int = 5
    share_close_minutes: int = 60


LIMITS = ("min_contribution", "max_contributors", "guests", "over_target", "share_depth", "shares_per_request")


def _money(value: Any, field_: str) -> Decimal:
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise Rejected(field_, "invalid_amount") from None
    if not amount.is_finite() or amount <= ZERO or amount != amount.quantize(CENT):
        raise Rejected(field_, "invalid_amount")
    return amount.quantize(CENT)


def text(value: str, field_: str) -> str:
    cleaned = " ".join((value or "").split())
    if len(cleaned) > TEXT_MAX:
        raise Rejected(field_, "too_long")
    return cleaned


def stricter(policy: Policy, limits: dict | None) -> Policy:
    """The place's policy narrowed by a request's own limits. A limit only ever makes it stricter: a looser or
    malformed value is ignored, so stored limits can never widen what the place allows."""
    if not limits:
        return policy
    changes: dict[str, Any] = {}
    try:
        least = Decimal(str(limits.get("min_contribution", "")))
        if least > policy.min_contribution:
            changes["min_contribution"] = least
    except (InvalidOperation, ValueError):
        pass
    most = limits.get("max_contributors")
    if isinstance(most, int) and not isinstance(most, bool) and most > 0 and (
            not policy.max_contributors or most < policy.max_contributors):
        changes["max_contributors"] = most
    for key in ("guests", "over_target"):
        if limits.get(key) is False:
            changes[key] = False
    for key in ("share_depth", "shares_per_request"):
        value = limits.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < getattr(policy, key):
            changes[key] = value
    return replace(policy, **changes) if changes else policy


def limits(policy: Policy, asked: dict | None) -> dict:
    """A requester's limits, checked against the place's policy: only stricter ones, and only where the place
    allows them. Values no stricter than the policy are dropped."""
    if not asked:
        return {}
    if not policy.requester_limits:
        raise Rejected("limits", "limits_not_allowed")
    out: dict[str, Any] = {}
    for key, value in asked.items():
        if key not in LIMITS:
            raise Rejected("limits", "unknown_limit")
        if key in ("guests", "over_target"):
            if not isinstance(value, bool) or (value and not getattr(policy, key)):
                raise Rejected("limits", "limit_too_loose")
            if not value and getattr(policy, key):
                out[key] = False
        elif key == "min_contribution":
            least = _money(value, "limits")
            if least < policy.min_contribution:
                raise Rejected("limits", "limit_too_loose")
            if least > policy.min_contribution:
                out[key] = str(least)
        else:
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise Rejected("limits", "limit_too_loose")
            if key == "max_contributors":
                if value < 1 or (policy.max_contributors and value > policy.max_contributors):
                    raise Rejected("limits", "limit_too_loose")
                if not policy.max_contributors or value < policy.max_contributors:
                    out[key] = value
            else:
                if value > getattr(policy, key):
                    raise Rejected("limits", "limit_too_loose")
                if value < getattr(policy, key):
                    out[key] = value
    return out


def expiry(policy: Policy, at: datetime, hours: Any) -> datetime:
    asked = policy.expiry_hours if hours in (None, "", 0) else hours
    if not isinstance(asked, int) or isinstance(asked, bool) or asked < 1:
        raise Rejected("hours", "invalid_hours")
    return at + timedelta(hours=min(asked, policy.max_expiry_hours))


def remaining(req: Request, reserved: Decimal) -> Decimal:
    """Still needed, counting the contributions whose payment is awaited and still reserved."""
    return max(ZERO, req.target - req.collected - reserved).quantize(CENT)


def why_closed(req: Request, at: datetime) -> str:
    """Why a request takes no contributions now; empty when it does."""
    if req.state != OPEN:
        return req.state
    if req.expires_at is not None and at >= req.expires_at:
        return EXPIRED
    if req.collected >= req.target:
        return FUNDED
    return ""


def contribution(req: Request, policy: Policy, reserved: Decimal, at: datetime, amount: Any, *,
                 signed_in: bool) -> Decimal:
    """The amount a contribution may pay, checked: never clamped."""
    why = why_closed(req, at)
    if why:
        raise Refused(f"request_{why}")
    if not signed_in and not policy.guests:
        raise Refused("sign_in_to_contribute")
    if policy.max_contributors and req.contributors >= policy.max_contributors:
        raise Refused("request_full")
    total, left = _money(amount, "amount"), remaining(req, reserved)
    if left == ZERO and not policy.over_target:
        raise Refused("request_reserved")
    least = min(policy.min_contribution, left) if left else policy.min_contribution
    if total < least:
        raise Rejected("amount", "contribution_too_small")
    if total > left and not policy.over_target:
        raise Rejected("amount", "contribution_too_large")
    return total


def share_refusal(parent: Request, policy: Policy, at: datetime, *, by_requester: bool, has_share: bool,
                  shares: int, closes_at: datetime) -> str:
    """Why a share of ``parent`` may not be opened; empty when it may. ``policy`` is the parent's, with its own
    limits; ``closes_at`` is when the share would have to close."""
    if by_requester:
        return "share_own_request"
    if why_closed(parent, at):
        return "request_closed"
    if policy.share_depth <= 0:
        return "shares_off"
    if parent.depth + 1 > policy.share_depth:
        return "share_too_deep"
    if has_share:
        return "already_sharing"
    if shares >= policy.shares_per_request:
        return "too_many_shares"
    if closes_at <= at:
        return "request_closing"
    return ""


def share_amount(parent: Request, policy: Policy, reserved: Decimal, pledged: Decimal, amount: Any) -> Decimal:
    """What a share may cover: at least the minimum (or what is left), at most what the request still needs once
    the other open shares are counted."""
    left = max(ZERO, remaining(parent, reserved) - pledged)
    if left == ZERO:
        raise Refused("fully_shared")
    total = _money(amount, "amount")
    if total < min(policy.min_contribution, left):
        raise Rejected("amount", "contribution_too_small")
    if total > left:
        raise Rejected("amount", "contribution_too_large")
    return total


def public_name(c: Contribution, show: bool) -> str | None:
    """The name the public page may show; None for anonymous."""
    return c.name or None if show and not c.anonymous else None
