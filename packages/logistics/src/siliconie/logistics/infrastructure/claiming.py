"""Shipments as things claims are made for. Claims are against the carrier. The shop that sent it claims for
itself (its staff who send), and the recipient for themself; at most what the goods were worth, when that is
known. When the carrier approves a shop's claim, the carrier owes the shop that much (settlement)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on, plugin

from siliconie.claims.interface.api import Subject
from siliconie.settlement.interface import api as settlement

from ..application.ports import SHIPMENT
from ..application.shipments import CLAIM
from .following import SHIP, _shipment, _staff


@plugin("logistics_shipment_claims", default=True)
class ShipmentClaims(Subject):
    type = SHIPMENT

    def against(self, subject_id: str) -> UUID | None:
        s = _shipment(subject_id)
        return s.carrier_id if s else None

    def label(self, subject_id: str) -> str:
        s = _shipment(subject_id)
        return s.tracking_code if s else ""

    def claimant(self, ctx: Any, subject_id: str) -> str | None:
        s = _shipment(subject_id)
        if s is None or ctx.actor.anonymous or s.carrier_id is None:
            return None
        if ctx.container.id == s.shipper_id and s.carrier_id != s.shipper_id and _staff(ctx, s.shipper_id, (SHIP,)):
            return "place"
        return "person" if ctx.actor.id == s.recipient else None

    def worth(self, subject_id: str) -> tuple[Decimal, str] | None:
        s = _shipment(subject_id)
        return (s.value, s.currency or "TZS") if s is not None and s.value else None


@on("claims.claim.decided")
def claim_decided(ctx: Context, event: Any) -> None:
    if event.subject_type != SHIPMENT or not event.approved or not event.claimant_place:
        return
    s = _shipment(event.subject_id)
    if s is not None and s.carrier_id and Decimal(event.amount) > 0:
        settlement.owe(s.carrier_id, s.shipper_id, event.amount, event.currency, CLAIM, source_type="claims.claim",
                       source_id=event.claim, memo=f"Claim for {s.tracking_code}")


LISTENERS = [claim_decided]
