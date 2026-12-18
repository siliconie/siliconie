"""Subscriptions' events. Each is emitted in the plan's place once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("subscriptions.subscription.started")
class SubscriptionStarted:
    """Someone subscribed: their trial began, or the first period was paid (``amount``, "0.00" for a trial or a
    free plan)."""

    subscription: UUID
    plan: UUID
    plan_name: str
    container: UUID
    subscriber: UUID
    status: str
    amount: str
    currency: str
    period_end: str
    source: str = "checkout"


@event("subscriptions.subscription.renewed")
class SubscriptionRenewed:
    """A new period was paid from the subscriber's credit."""

    subscription: UUID
    plan: UUID
    plan_name: str
    container: UUID
    subscriber: UUID
    amount: str
    currency: str
    period_end: str


@event("subscriptions.subscription.payment_failed")
class PaymentFailed:
    """A period could not be paid: the subscriber's credit fell short. It is tried again at ``retry_at``, unless
    this was the last try (``will_cancel``)."""

    subscription: UUID
    plan: UUID
    plan_name: str
    container: UUID
    subscriber: UUID
    amount: str
    currency: str
    failed_count: int
    max_failures: int
    will_cancel: bool
    retry_at: str = ""


@event("subscriptions.subscription.canceled")
class SubscriptionCanceled:
    """A subscription ended: ``reason`` is by_subscriber, by_manager, period_end or payment_failed."""

    subscription: UUID
    plan: UUID
    plan_name: str
    container: UUID
    subscriber: UUID
    reason: str
    by: UUID | None = None


@event("subscriptions.plan.changed")
class PlanChanged:
    """A plan was made, changed, archived or brought back, so what shows it (such as a listing) may refresh."""

    plan: UUID
    container: UUID
    status: str


ALL = [SubscriptionStarted, SubscriptionRenewed, PaymentFailed, SubscriptionCanceled, PlanChanged]
