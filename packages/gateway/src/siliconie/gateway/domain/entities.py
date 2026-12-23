"""What the gateway keeps.

An outside system (a *client*: a service account of the place, calling with an API key) asks the gateway to
collect, pay out or refund money. Each request is a *transaction*, named by the client's own reference, so asking
twice with one reference does it once. When its payment settles, the gateway tells the client by a *delivery*: a
signed POST to the place's callback URL, tried again later while the client does not answer.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

COLLECT, PAY_OUT, REFUND = "collect", "pay_out", "refund"
PENDING, DELIVERED, FAILED, SKIPPED = "pending", "delivered", "failed", "skipped"


@dataclass
class Client:
    """A service account of the place, allowed to use the gateway here with some of its permissions."""

    container_id: UUID
    account_id: UUID
    name: str
    permissions: list[str]
    added_by: UUID | None = None
    created_at: datetime | None = None
    test: bool = False  # a test client: its payments go to a sandbox provider and move no money


@dataclass
class Transaction:
    id: UUID
    container_id: UUID
    client_id: UUID
    kind: str
    reference: str
    payment_id: UUID | None = None
    created_at: datetime | None = None
    test: bool = False


@dataclass
class Delivery:
    id: UUID
    container_id: UUID
    transaction_id: UUID
    event: str  # payment.succeeded or payment.failed
    status: str = PENDING
    attempts: int = 0
    last_status: int | None = None
    last_error: str = ""
    created_at: datetime | None = None
    next_at: datetime | None = None
    delivered_at: datetime | None = None
