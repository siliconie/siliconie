"""A bid's rates, kept in boq."""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from siliconie.boq.interface import api as boq
from siliconie.credentials.interface import api as credentials

from ..domain import entities as e
from ..domain import rules
from .ports import BID, store


def current(bid: e.Bid) -> UUID:
    """The improved rates when there are any, else those it was submitted with."""
    found = bid.improved_id or bid.offer_id
    assert found is not None
    return found


def total(offer_id: UUID) -> Decimal:
    return Decimal(boq.offer(offer_id)["total"])


def back_to_draft(tender: e.Tender, bid: e.Bid) -> None:
    """A draft again, on the tender's bill as it stands, with the rates that still fit. Credentials handed over are
    taken back until it is submitted again."""
    old = boq.offer(bid.offer_id)
    version = boq.version(tender.version_id, blank=True)
    made = boq.offer_start(tender.version_id, BID, bid.id)
    boq.offer_set(made["id"], rules.carried(old["lines"], version), note=old["note"])
    if old["status"] == "draft":
        boq.offer_remove(old["id"])
    if bid.status == e.SUBMITTED:
        credentials.take_back(tender.container_id, BID, bid.id)
    bid.offer_id, bid.status, bid.submitted_at = made["id"], e.DRAFT, None
    store().bids.save(bid)
