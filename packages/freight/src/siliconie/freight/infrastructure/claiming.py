"""Bookings as things claims are made for: against the carrier, by the shipper's staff who book, up to what the
goods were worth. When the carrier approves one, the carrier owes the shipper that much (settlement)."""
from __future__ import annotations

import dataclasses
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, on, plugin, registry

from siliconie.claims.interface.api import Subject
from siliconie.settlement.interface import api as settlement

from ..application.ports import BOOKING, as_uuid, store
from ..domain import entities as e

BOOK = "freight.book"  # as interface.manage names it
CLAIM = "freight.claim"


def _booking(subject_id: Any) -> e.Booking | None:
    try:
        return store().bookings.get(as_uuid(subject_id))
    except ValueError:
        return None


def _books_there(ctx: Any, place: UUID) -> bool:
    there = registry.one("kernel.container_directory").resolve(place)
    return there is not None and allowed(dataclasses.replace(ctx, container=there), BOOK)


@plugin("freight_booking_claims", default=True)
class BookingClaims(Subject):
    type = BOOKING

    def against(self, subject_id: str) -> UUID | None:
        b = _booking(subject_id)
        return b.container_id if b else None

    def label(self, subject_id: str) -> str:
        b = _booking(subject_id)
        return (b.bill_number or b.reference) if b else ""

    def claimant(self, ctx: Any, subject_id: str) -> str | None:
        b = _booking(subject_id)
        if b is None or ctx.actor.anonymous or b.status in (e.REQUESTED, e.REJECTED, e.CANCELLED):
            return None
        mine = ctx.container.id == b.shipper_id and b.shipper_id != b.container_id
        return "place" if mine and _books_there(ctx, b.shipper_id) else None

    def worth(self, subject_id: str) -> tuple[Decimal, str] | None:
        b = _booking(subject_id)
        return (b.value, b.currency) if b is not None and b.value else None


@on("claims.claim.decided")
def claim_decided(ctx: Context, event: Any) -> None:
    if event.subject_type != BOOKING or not event.approved or not event.claimant_place:
        return
    b = _booking(event.subject_id)
    if b is not None and Decimal(event.amount) > 0:
        settlement.owe(b.container_id, b.shipper_id, event.amount, event.currency, CLAIM,
                       source_type="claims.claim", source_id=event.claim, memo=f"Claim for {b.bill_number}")


LISTENERS = [claim_decided]
