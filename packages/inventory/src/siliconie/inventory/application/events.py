"""Inventory's events. Each is emitted in the item's place once the change is saved. Prices and quantities are
decimal strings."""
from uuid import UUID

from siliconie.kernel import event


@event("inventory.item.published")
class ItemPublished:
    """An item became active: it may be listed and sold."""

    item: UUID
    container: UUID
    kind: str
    title: str


@event("inventory.item.archived")
class ItemArchived:
    item: UUID
    container: UUID


@event("inventory.item.changed")
class ItemChanged:
    """An item, one of its variants or its pictures changed; a package showing it (such as a listing) may refresh."""

    item: UUID
    container: UUID
    status: str


@event("inventory.price.changed")
class PriceChanged:
    variant: UUID
    item: UUID
    container: UUID
    price: str
    previous: str
    currency: str


@event("inventory.stock.moved")
class StockMoved:
    variant: UUID
    item: UUID
    container: UUID
    kind: str
    delta: str
    on_hand: str
    reference: str = ""


@event("inventory.stock.low")
class StockLow:
    """On hand fell to or under the reorder level (told once each time it crosses)."""

    variant: UUID
    item: UUID
    container: UUID
    title: str
    on_hand: str
    reorder_level: str


@event("inventory.stock.out")
class StockOut:
    """Nothing is left on hand (told once each time it crosses)."""

    variant: UUID
    item: UUID
    container: UUID
    title: str


@event("inventory.batch.expiring")
class BatchExpiring:
    batch: UUID
    variant: UUID
    item: UUID
    container: UUID
    title: str
    lot: str
    expiry_date: str
    on_hand: str


@event("inventory.delivered")
class Delivered:
    """A digital deliverable was handed to a buyer for a sale."""

    grant: UUID
    item: UUID
    container: UUID
    person: UUID
    reference: str
    kind: str


ALL = [ItemPublished, ItemArchived, ItemChanged, PriceChanged, StockMoved, StockLow, StockOut, BatchExpiring,
       Delivered]
