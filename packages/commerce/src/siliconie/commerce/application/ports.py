"""Commerce's ports: its store; how orders are delivered (a ``Shipping`` plug-in, such as logistics); what is taken
off prices (a ``Discounts`` plug-in, such as promotions); and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import (Conflict, Context, Contract, Invalid, Mode, NotEntitled, NotFound, contract, registry,
                              types)

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Carts, Lines, Orders, Refunds, Returns, Reviews


@contract
class Store(Contract):
    name = "commerce.store"
    mode = Mode.ONE

    carts: Carts
    orders: Orders
    lines: Lines
    refunds: Refunds
    returns: Returns
    reviews: Reviews


@contract
class Shipping(Contract):
    """Delivery for orders, plugged in by a package that carries things (logistics). Without one, orders are
    picked up. Report how a shipment moves with ``commerce.api.shipment_moved``."""

    name = "commerce.shipping"
    mode = Mode.ALL

    def quote(self, place: UUID, address: dict[str, Any], weight_grams: int, value: Decimal,
              currency: str) -> dict[str, Any] | None:
        """What delivering there costs: ``{"fee": Decimal, "eta_days": int | None}``, or None when the place does
        not deliver there."""
        raise NotImplementedError

    def ship(self, there: Context, order: dict[str, Any]) -> dict[str, Any]:
        """Send a paid order's goods: ``order`` has id, number, buyer, address, phone, lines (title, quantity),
        weight_grams, value, currency, fee and pickup_code (to give at the door). Answers ``{"shipment",
        "tracking_code"}``."""
        raise NotImplementedError

    def cancel(self, there: Context, shipment_id: str) -> bool:
        """Call a shipment off, if it has not left."""
        raise NotImplementedError


@contract
class Discounts(Contract):
    """Prices off what places sell, plugged in by a package that keeps promotions. Without one, things cost what
    their offers say.

    ``price`` takes one place's lines at today's prices, ``[{"key", "offer_type", "offer", "item", "categories",
    "quantity", "unit_price"}]``, and the code the buyer gave (or ""). It answers ``{"lines": {key: {"unit_price"
    (a lower one, or None), "label", "discount" (taken off the line, or None), "deals" (other offers it is part
    of)}}, "discount" (all taken off), "note" (what for, for the invoice), "free_delivery", "applied" (what to
    count, given back to ``redeem``)}``; it refuses a code that cannot be used with Conflict."""

    name = "commerce.discounts"
    mode = Mode.ALL

    def price(self, place: UUID, buyer: UUID | None, currency: str, lines: list[dict[str, Any]],
              code: str = "") -> dict[str, Any]:
        raise NotImplementedError

    def redeem(self, there: Context, reference: str, buyer: UUID | None, applied: dict[str, Any]) -> None:
        """An order was placed with what ``price`` answered: count its uses (refuse with Conflict when one ran
        out meanwhile)."""

    def release(self, there: Context, reference: str) -> None:
        """The order was called off: give its uses back."""


@contract
class Offer(Contract):
    """Something places sell through commerce, plugged in for a type that implements ``commerce.offer``: an
    inventory variant, a subscription plan, a ticket. Commerce keeps carts, orders, payment and refunds; the offer
    says what the thing is and costs, holds and sells it, and hands it over once paid.

    ``describe`` answers a dict with: ``id``, ``place``, ``item`` (what reviews and listings are about), ``title``,
    ``price`` and ``currency``, ``kind`` (``physical``, ``digital``, ``service`` or ``subscription``), ``options``,
    ``for_sale``, ``available`` (a Decimal, or None when not counted), ``weight_grams`` (each), ``max_quantity``
    (None: any). The hooks below that hold or let go take every line of one order of this type at once, as
    ``[{"offer": id, "quantity": Decimal}]``."""

    name = "commerce.offer"
    mode = Mode.ALL
    type: str = ""
    returnable: bool = True  # whether a buyer may send it back once handed over

    def describe(self, offer_id: UUID) -> dict[str, Any] | None:
        raise NotImplementedError

    def offers_of(self, item_id: UUID) -> list[UUID]:
        """The offers that sell one listed thing (such as an item's variants), for its lowest price. By default
        the thing is itself the offer."""
        return [item_id]

    def refuse(self, person: UUID, found: dict[str, Any]) -> str:
        """Why this person may not buy it now (a message code), or ""."""
        return ""

    def reserve(self, there: Context, lines: list[dict[str, Any]], reference: str, minutes: int) -> None:
        """Hold the lines while the buyer pays."""

    def extend(self, there: Context, reference: str, until: datetime) -> None:
        """Keep what ``reference`` holds until ``until`` (such as while others pay for the order). Offers that
        hold nothing need not answer."""
        return None

    def commit(self, there: Context, reference: str, lines: list[dict[str, Any]]) -> None:
        """The order was paid: what was held is sold."""

    def release(self, there: Context, reference: str) -> None:
        """The order went unpaid: let go of what was held."""

    def void(self, there: Context, reference: str) -> None:
        """A paid order was called off before anything was handed over: undo the sale."""

    def hand_over(self, there: Context, offer_id: UUID, buyer: UUID, quantity: Decimal, reference: str,
                  paid: Decimal, currency: str) -> dict[str, Any]:
        """Give a paid ``digital`` or ``subscription`` line to the buyer. Answers what to keep on the line; refuse
        with Conflict (its code is kept as the line's reason) when it cannot be."""
        raise NotImplementedError

    def take_back(self, there: Context, offer_id: UUID, quantity: Decimal, line_reference: str, reference: str,
                  note: str) -> None:
        """A return came back: goods back on the shelf, digital goods taken back."""


def offer(offer_type: str) -> Offer:
    """The plug-in that sells this type of offer; refused as not for sale when there is none."""
    found = types.serving("commerce.offer", str(offer_type or ""))
    if found is None:
        raise NotFound(code="variant_not_for_sale")
    return found


def store() -> Store:
    return registry.one("commerce.store")


def shipping() -> Shipping | None:
    found = registry.active("commerce.shipping")
    return found[0] if found else None


def discounts() -> Discounts | None:
    found = registry.active("commerce.discounts")
    return found[0] if found else None


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def entitled(there: Context, operation: str = "commerce") -> bool:
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


def require_entitled(there: Context, operation: str = "commerce") -> None:
    if not entitled(there, operation):
        raise NotEntitled()


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
