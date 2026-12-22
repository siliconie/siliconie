"""Inventory for a place's staff (``manage``): its inventories, categories and fields, its items and their variants,
prices and deliverables, and its stock. Seeing costs needs ``inventory.costs``; moving stock needs
``inventory.stock``, so a stock keeper may count and receive without changing the catalogue."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, NotFound, Page, allowed, command, page_of, query

from ..application import catalogue, digital, items, stock
from ..application.ports import store
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ = "inventory.read"
CATALOGUE = "inventory.catalogue"
STOCK = "inventory.stock"
COSTS = "inventory.costs"
PERMISSIONS = [READ, CATALOGUE, STOCK, COSTS]
IMPORT_LIMIT = (Limit(10, 60, per="actor"),)


@dataclass
class Nothing:
    pass


@dataclass
class ById:
    id: UUID


def _costs(ctx: Context) -> bool:
    return allowed(ctx, COSTS)


def _item(ctx: Context, item: e.Item) -> dict[str, Any]:
    s = store()
    costs = _costs(ctx)
    parts = []
    if item.components:
        found = s.variants.many([UUID(c["variant"]) for c in item.components])
        owners = s.items.many([v.item_id for v in found.values()])
        for c in item.components:
            v = found.get(UUID(c["variant"]))
            if v is not None:
                parts.append({"variant": v.id, "item": v.item_id, "title": owners[v.item_id].title,
                              "options": v.options, "quantity": shapes.qty(Decimal(c["quantity"])),
                              "price": shapes.money(v.price)})
    out = shapes.item(item, s.variants.of(item.id), s.deliverables.of(item.id), costs=costs, components=parts)
    for d in out["deliverables"]:
        if d["kind"] == e.KEYS:
            d["keys_left"], d["keys_given"] = s.keys.counts(d["id"])
    if parts:
        out["parts_total"] = shapes.money(sum((Decimal(p["price"]) * Decimal(p["quantity"]) for p in parts),
                                              Decimal(0)))
    return out


# Inventories, categories and fields.

@query("inventory.inventory.list", permission=READ, audiences=MANAGE)
def inventory_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The place's inventories, the main one first, with how many items each holds."""
    s = store()
    return {"items": [shapes.inventory(x, s.items.of_inventory(x.id)) for x in catalogue.inventories(ctx)]}


@dataclass
class NewInventory:
    name: str
    position: int = 0


@command("inventory.inventory.create", permission=CATALOGUE, audiences=MANAGE)
def inventory_create(ctx: Context, data: NewInventory) -> dict[str, Any]:
    """Add an inventory, such as "Warehouse". It has its own items and categories."""
    return shapes.inventory(catalogue.create_inventory(ctx, data.name, data.position))


@dataclass
class InventoryChange:
    id: UUID
    name: str | None = None
    position: int | None = None


@command("inventory.inventory.update", permission=CATALOGUE, audiences=MANAGE)
def inventory_update(ctx: Context, data: InventoryChange) -> dict[str, Any]:
    return shapes.inventory(catalogue.update_inventory(ctx, data.id, data.name, data.position))


@command("inventory.inventory.remove", permission=CATALOGUE, audiences=MANAGE)
def inventory_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Remove an inventory that holds no items, with its categories. The main one stays."""
    catalogue.remove_inventory(ctx, data.id)
    return {"removed": True}


@dataclass
class ByInventory:
    inventory: UUID | None = None  # empty: every inventory


@query("inventory.category.list", permission=READ, audiences=MANAGE)
def category_list(ctx: Context, data: ByInventory) -> dict[str, Any]:
    """Categories, with how many items each holds; ``parent`` makes the tree."""
    counts = store().categories.counts(ctx.container.id)
    return {"items": [shapes.category(c, counts.get(c.id, 0)) for c in catalogue.categories(ctx, data.inventory)]}


@dataclass
class NewCategory:
    name: str
    inventory: UUID | None = None  # empty: the parent's, or the main inventory
    parent: UUID | None = None
    position: int = 0


@command("inventory.category.create", permission=CATALOGUE, audiences=MANAGE)
def category_create(ctx: Context, data: NewCategory) -> dict[str, Any]:
    return shapes.category(catalogue.create_category(ctx, data.name, data.inventory, data.parent, data.position))


@dataclass
class CategoryChange:
    id: UUID
    name: str | None = None
    parent: UUID | None = None
    top_level: bool = False  # move it to the top of its inventory
    position: int | None = None


@command("inventory.category.update", permission=CATALOGUE, audiences=MANAGE)
def category_update(ctx: Context, data: CategoryChange) -> dict[str, Any]:
    """Rename or move a category. It cannot go inside itself, nor more than 8 levels deep."""
    given: dict[str, Any] = {k: getattr(data, k) for k in ("name", "position") if getattr(data, k) is not None}
    if data.parent is not None or data.top_level:
        given["parent"] = None if data.top_level else data.parent
    return shapes.category(catalogue.update_category(ctx, data.id, given))


@command("inventory.category.remove", permission=CATALOGUE, audiences=MANAGE)
def category_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Remove a category. Its sub-categories and items move up into its parent; nothing else is removed."""
    children, moved = catalogue.remove_category(ctx, data.id)
    return {"removed": True, "children_moved": children, "items_moved": moved}


@query("inventory.field.list", permission=READ, audiences=MANAGE)
def field_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The extra fields the place's items carry."""
    return {"items": [shapes.field(f) for f in catalogue.fields(ctx)]}


@dataclass
class NewField:
    key: str  # such as dosage_form
    label: str  # such as Dosage form
    kind: str = "text"  # text, number, date, flag or choice
    choices: list[str] = field(default_factory=list)
    required: bool = False
    position: int = 0


@command("inventory.field.create", permission=CATALOGUE, audiences=MANAGE)
def field_create(ctx: Context, data: NewField) -> dict[str, Any]:
    return shapes.field(catalogue.create_field(ctx, data.__dict__))


@dataclass
class FieldChange:
    id: UUID
    label: str | None = None
    choices: list[str] | None = None
    required: bool | None = None
    position: int | None = None


@command("inventory.field.update", permission=CATALOGUE, audiences=MANAGE)
def field_update(ctx: Context, data: FieldChange) -> dict[str, Any]:
    """Change a field's label, choices or place; its key and kind stay."""
    return shapes.field(catalogue.update_field(ctx, data.id, {k: v for k, v in data.__dict__.items()
                                                              if v is not None and k != "id"}))


@command("inventory.field.remove", permission=CATALOGUE, audiences=MANAGE)
def field_remove(ctx: Context, data: ById) -> dict[str, Any]:
    catalogue.remove_field(ctx, data.id)
    return {"removed": True}


# Items.

@dataclass
class Listing(Page):
    inventory: UUID | None = None
    category: UUID | None = None
    status: str = ""  # draft, active or archived
    kind: str = ""
    search: str = ""  # words of the title or brand, or a SKU or barcode
    stock: str = ""  # low or out


@query("inventory.item.list", permission=READ, audiences=MANAGE)
def item_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The place's items, newest first."""
    costs, s = _costs(ctx), store()

    by_item: dict[UUID, list[e.Variant]] = {}

    def fetch(before: str | None, limit: int) -> list[e.Item]:
        found = s.items.page(ctx.container.id, before, limit, inventory=data.inventory, category=data.category,
                             status=data.status, kind=data.kind, search=data.search.strip()[:100], stock=data.stock)
        by_item.update(s.variants.of_items([i.id for i in found]))
        return found

    return page_of(ctx, fetch, data, lambda i: shapes.brief(i, by_item.get(i.id, []), costs=costs))


@query("inventory.item.show", permission=READ, audiences=MANAGE)
def item_show(ctx: Context, data: ById) -> dict[str, Any]:
    """An item with its variants, stock, deliverables and, for a bundle, its parts. Each of its media has a
    short-lived ``url`` to show it."""
    from siliconie.storage.interface import api as storage

    out = _item(ctx, items.find(ctx, data.id))
    for m in out["media"]:
        try:
            m["url"] = storage.link(ctx, UUID(m["file"]))["url"]
        except NotFound:
            m["url"] = None
    return out


@dataclass
class ItemFields:
    title: str | None = None
    kind: str | None = None  # physical, digital, service, or another word
    inventory: UUID | None = None  # empty: the main one
    category: UUID | None = None
    description: str | None = None
    currency: str | None = None  # empty: the place's (inventory.currency)
    pictures: list[str] | None = None  # files uploaded with inventory.picture.upload, the first is the cover
    # pictures and videos (inventory.media.upload), in order: [{"file", "caption", "alt", "match": {"colour": ...}}]
    media: list[dict[str, Any]] | None = None
    tags: list[str] | None = None
    brand: str | None = None
    unit: str | None = None  # what one is, such as bottle, kg or hour
    attributes: dict[str, Any] | None = None  # the place's extra fields, by key
    options: list[dict[str, Any]] | None = None  # what variants differ by: [{"name": "size", "values": [...]}]
    tracked: bool | None = None  # count its stock
    batches: bool | None = None  # keep its stock in batches with lot numbers and expiry dates
    components: list[dict[str, Any]] | None = None  # a bundle's parts: [{"variant", "quantity"}]
    details: dict[str, Any] | None = None  # physical: weight_grams, length_cm...; service: duration_minutes...
    # The default variant:
    sku: str | None = None
    barcode: str | None = None
    base_price: str | None = None
    discount_percent: str | None = None
    tax_rate: str | None = None
    transport: str | None = None
    cost: str | None = None
    reorder_level: str | None = None


GIVEN = (*items.ITEM_FIELDS, "sku", "barcode", *items.PRICE_FIELDS, "cost", "reorder_level")


def _given(data: Any) -> dict[str, Any]:
    out = {k: getattr(data, k) for k in GIVEN if getattr(data, k, None) is not None}
    if getattr(data, "no_category", False):
        out["category"] = None
    return out


@dataclass(kw_only=True)
class NewItem(ItemFields):
    title: str
    opening: str | None = None  # a tracked item's opening stock
    lot: str | None = None  # with batches: the opening stock's lot
    expiry_date: date | None = None
    variants: list[dict[str, Any]] | None = None  # several variants at once, each with its options, price, opening


@command("inventory.item.create", permission=CATALOGUE, audiences=MANAGE)
def item_create(ctx: Context, data: NewItem) -> dict[str, Any]:
    """Make an item, a draft. Without ``variants`` it has one default variant priced from the top level."""
    given = _given(data)
    for key in ("opening", "lot", "expiry_date"):
        if getattr(data, key) is not None:
            given[key] = getattr(data, key)
    return _item(ctx, items.create(ctx, given, data.variants))


@dataclass(kw_only=True)
class ItemChange(ItemFields):
    id: UUID
    no_category: bool = False  # take it out of its category


@command("inventory.item.update", permission=CATALOGUE, audiences=MANAGE)
def item_update(ctx: Context, data: ItemChange) -> dict[str, Any]:
    """Change an item; what is not given stays. Prices given here are the default variant's."""
    return _item(ctx, items.update(ctx, data.id, _given(data)))


@command("inventory.item.publish", permission=CATALOGUE, audiences=MANAGE)
def item_publish(ctx: Context, data: ById) -> dict[str, Any]:
    """Make an item active, so it may be listed and sold."""
    return _item(ctx, items.publish(ctx, data.id))


@command("inventory.item.archive", permission=CATALOGUE, audiences=MANAGE)
def item_archive(ctx: Context, data: ById) -> dict[str, Any]:
    """Take an item off sale; it keeps its stock and history."""
    return _item(ctx, items.archive(ctx, data.id))


@command("inventory.item.duplicate", permission=CATALOGUE, audiences=MANAGE)
def item_duplicate(ctx: Context, data: ById) -> dict[str, Any]:
    """A draft copy, without SKUs, stock or keys."""
    return _item(ctx, items.duplicate(ctx, data.id))


@command("inventory.item.remove", permission=CATALOGUE, audiences=MANAGE)
def item_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Remove a draft that never moved stock; anything else is archived instead."""
    items.remove(ctx, data.id)
    return {"removed": True}


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@command("inventory.picture.upload", permission=CATALOGUE, audiences=MANAGE)
def picture_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a picture for items; send its bytes where this says, then finish it."""
    f, target = items.picture_upload(ctx, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@command("inventory.media.upload", permission=CATALOGUE, audiences=MANAGE)
def media_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a picture or a video for items (each kind has its own limits); then finish it and give it in
    the item's ``media``."""
    f, target = items.media_upload(ctx, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@dataclass
class ByFile:
    file: UUID


@command("inventory.upload.finish", permission=CATALOGUE, audiences=MANAGE)
def upload_finish(ctx: Context, data: ByFile) -> dict[str, Any]:
    """Say a picture's or a deliverable's bytes were sent."""
    return items.finish_upload(ctx, data.file, (items.PICTURE, items.VIDEO, digital.FILE_PURPOSE))


@dataclass
class Files:
    files: list[UUID] = field(default_factory=list)  # up to 100 pictures or videos of this place's items


@query("inventory.picture.links", permission=READ, audiences=MANAGE)
def picture_links(ctx: Context, data: Files) -> dict[str, Any]:
    """Short-lived links to pictures and videos of this place's items, by file id, for anyone who may see the
    items (not only who uploaded them). A file that is not one, or not ready, is left out."""
    return {"links": items.picture_links(ctx, data.files)}


# Variants and prices.

@dataclass
class VariantFields:
    options: dict[str, str] | None = None
    sku: str | None = None
    barcode: str | None = None
    base_price: str | None = None
    discount_percent: str | None = None
    tax_rate: str | None = None
    transport: str | None = None
    cost: str | None = None
    active: bool | None = None
    position: int | None = None
    reorder_level: str | None = None
    picture: str | None = None  # a picture uploaded for items; "" takes it off


@dataclass(kw_only=True)
class NewVariant(VariantFields):
    item: UUID
    opening: str | None = None
    lot: str | None = None
    expiry_date: date | None = None


@command("inventory.variant.create", permission=CATALOGUE, audiences=MANAGE)
def variant_create(ctx: Context, data: NewVariant) -> dict[str, Any]:
    """Add a variant to an item with options; without a price it costs what the default does."""
    items.create_variant(ctx, data.item, {k: v for k, v in data.__dict__.items() if v is not None and k != "item"})
    return _item(ctx, items.find(ctx, data.item))


@dataclass(kw_only=True)
class VariantChange(VariantFields):
    id: UUID
    clear_reorder_level: bool = False
    clear_cost: bool = False
    note: str = ""  # why the price changed, kept with it


@command("inventory.variant.update", permission=CATALOGUE, audiences=MANAGE)
def variant_update(ctx: Context, data: VariantChange) -> dict[str, Any]:
    """Change a variant. A new price or cost is kept in its history."""
    given = {k: v for k, v in data.__dict__.items() if v is not None and k not in ("id", "clear_reorder_level",
                                                                                     "clear_cost")}
    if data.clear_reorder_level:
        given["reorder_level"] = None
    if data.clear_cost:
        given["cost"] = None
    if "cost" in given and not _costs(ctx):
        given.pop("cost")
    v = items.update_variant(ctx, data.id, given)
    return _item(ctx, items.find(ctx, v.item_id))


@command("inventory.variant.remove", permission=CATALOGUE, audiences=MANAGE)
def variant_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Remove a variant that never moved stock; otherwise turn it off (``active``)."""
    item_id = items.variant(ctx, data.id).item_id
    items.remove_variant(ctx, data.id)
    return _item(ctx, items.find(ctx, item_id))


@query("inventory.price.history", permission=READ, audiences=MANAGE)
def price_history(ctx: Context, data: ById) -> dict[str, Any]:
    """Every price a variant had, newest first."""
    costs = _costs(ctx)
    return {"items": [shapes.price_change(p, costs=costs) for p in items.prices(ctx, data.id)]}


# Digital deliverables.

@command("inventory.deliverable.upload", permission=CATALOGUE, audiences=MANAGE)
def deliverable_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a file buyers get; it is kept privately."""
    f, target = digital.upload(ctx, data.name, data.content_type, data.size)
    return {"file": f, "upload": target}


@dataclass
class NewDeliverable:
    item: UUID
    kind: str  # file, link or keys
    label: str = ""
    variant: UUID | None = None  # only for this variant
    file: UUID | None = None  # for a file
    url: str = ""  # for a link
    downloads: int | None = None  # how many times each buyer may download a file
    days: int | None = None  # how long each buyer may use it


@command("inventory.deliverable.create", permission=CATALOGUE, audiences=MANAGE)
def deliverable_create(ctx: Context, data: NewDeliverable) -> dict[str, Any]:
    """Add what buyers of a digital item get."""
    digital.create(ctx, data.item, data.__dict__)
    return _item(ctx, items.find(ctx, data.item))


@command("inventory.deliverable.remove", permission=CATALOGUE, audiences=MANAGE)
def deliverable_remove(ctx: Context, data: ById) -> dict[str, Any]:
    """Remove a deliverable; buyers keep what they already got."""
    item_id = digital.deliverable(ctx, data.id).item_id
    digital.remove(ctx, data.id)
    return _item(ctx, items.find(ctx, item_id))


@dataclass
class NewKeys:
    id: UUID  # the key pool
    keys: list[str]


@command("inventory.keys.add", permission=CATALOGUE, audiences=MANAGE)
def keys_add(ctx: Context, data: NewKeys) -> dict[str, Any]:
    """Add licence keys to a pool, at most 1000 at a time; one already there is skipped."""
    added = digital.add_keys(ctx, data.id, data.keys)
    left, given = store().keys.counts(data.id)
    return {"added": added, "keys_left": left, "keys_given": given}


# Stock.

@dataclass
class Move:
    variant: UUID
    kind: str  # receipt, return, waste or adjustment
    quantity: str  # above 0; an adjustment may be below 0
    note: str = ""
    lot: str | None = None  # with batches: which lot (required when stock comes in)
    expiry_date: date | None = None  # a new lot's expiry


@command("inventory.stock.move", permission=STOCK, audiences=MANAGE)
def stock_move(ctx: Context, data: Move) -> dict[str, Any]:
    """Record stock coming in, going back, written off, or corrected."""
    found = stock.move(ctx, data.variant, data.kind, data.quantity, note=data.note, lot=data.lot,
                       expiry=data.expiry_date)
    return {"movements": [shapes.movement(m) for m in found]}


@dataclass
class Count:
    variant: UUID
    quantity: str  # what is on the shelf
    lot: str | None = None
    note: str = ""


@command("inventory.stock.count", permission=STOCK, audiences=MANAGE)
def stock_count(ctx: Context, data: Count) -> dict[str, Any]:
    """Say what a count found; the book moves by the difference."""
    return {"movements": [shapes.movement(m) for m in stock.count(ctx, data.variant, data.quantity, lot=data.lot,
                                                                  note=data.note)]}


@dataclass
class Transfer:
    source: UUID
    target: UUID
    quantity: str
    note: str = ""
    lot: str | None = None
    target_lot: str | None = None


@command("inventory.stock.transfer", permission=STOCK, audiences=MANAGE)
def stock_transfer(ctx: Context, data: Transfer) -> dict[str, Any]:
    """Move stock from one variant to another, such as into another inventory."""
    found = stock.transfer(ctx, data.source, data.target, data.quantity, note=data.note, lot=data.lot,
                           target_lot=data.target_lot)
    return {"movements": [shapes.movement(m) for m in found]}


@dataclass
class LedgerOf(Page):
    variant: UUID | None = None


@query("inventory.stock.ledger", permission=READ, audiences=MANAGE)
def stock_ledger(ctx: Context, data: LedgerOf) -> dict[str, Any]:
    """A variant's movements, newest first."""
    return page_of(ctx, lambda before, limit: stock.ledger(ctx, data.variant, before, limit), data, shapes.movement)


@query("inventory.stock.batches", permission=READ, audiences=MANAGE)
def stock_batches(ctx: Context, data: ById) -> dict[str, Any]:
    """A variant's batches, first expiring first."""
    return {"items": [shapes.batch(b) for b in stock.batches(ctx, data.id)]}


@dataclass
class Expiring:
    days: int = 30


@query("inventory.stock.expiring", permission=READ, audiences=MANAGE)
def stock_expiring(ctx: Context, data: Expiring) -> dict[str, Any]:
    """Batches with stock left that expire within some days, expired ones too, soonest first."""
    s = store()
    found = stock.expiring(ctx, data.days)
    variants = s.variants.many([b.variant_id for b in found])
    owners = s.items.many([v.item_id for v in variants.values()])
    return {"items": [{**shapes.batch(b), "item": variants[b.variant_id].item_id,
                       "title": owners[variants[b.variant_id].item_id].title,
                       "options": variants[b.variant_id].options} for b in found if b.variant_id in variants]}


@query("inventory.stock.value", permission=COSTS, audiences=MANAGE)
def stock_value(ctx: Context, data: Nothing) -> dict[str, Any]:
    """By currency: what tracked stock on hand cost and sells for, and how much of it has no cost."""
    return {"currencies": {cur: {"cost": shapes.money(t["cost"]), "price": shapes.money(t["price"]),
                                 "uncosted": shapes.qty(t["uncosted"])} for cur, t in stock.value(ctx).items()}}


# Importing and exporting.

@dataclass
class Import:
    rows: list[dict[str, Any]]  # title, kind, category ("Drinks / Soft"), sku, barcode, base_price, on_hand...
    inventory: UUID | None = None
    existing: str = "skip"  # a row whose SKU is there already: skip or update


@command("inventory.item.import", permission=CATALOGUE, audiences=MANAGE, limits=IMPORT_LIMIT)
def item_import(ctx: Context, data: Import) -> dict[str, Any]:
    """Make items from rows, such as a spreadsheet's, at most 1000 at a time. Each refused row says why."""
    from siliconie.kernel import Invalid

    if len(data.rows) > 1000:
        raise Invalid(fields={"rows": "too_many"})
    return items.import_rows(ctx, data.rows, data.inventory, "update" if data.existing == "update" else "skip")


@query("inventory.item.export", permission=READ, audiences=MANAGE)
def item_export(ctx: Context, data: ByInventory) -> dict[str, Any]:
    """One row for each variant of an inventory's items, in the shape importing takes."""
    return {"rows": items.export_rows(ctx, data.inventory, _costs(ctx))}


# Bookings.

@dataclass
class BookingDays:
    first: date | None = None  # empty: today, where the place is
    days: int = 1


@query("inventory.booking.list", permission=READ, audiences=MANAGE)
def booking_list(ctx: Context, data: BookingDays) -> dict[str, Any]:
    """The place's booked service slots from a day, by start, for the day's work."""
    from ..application import bookings

    s = store()
    found = bookings.day(ctx, data.first, data.days)
    titles = {i.id: i.title for i in s.items.many(list({b.item_id for b in found})).values()} if found else {}
    return {"items": [{**shapes.booking(b), "title": titles.get(b.item_id, "")} for b in found]}


# Starter catalogues.

@query("inventory.starter.list", permission=READ, audiences=MANAGE)
def starter_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Starter catalogues to begin from: a pharmacy, a grocery, a salon... with what each brings."""
    from ..domain import starters

    return {"items": starters.listing()}


@dataclass
class Starter:
    code: str
    inventory: UUID | None = None


@command("inventory.starter.apply", permission=CATALOGUE, audiences=MANAGE, limits=IMPORT_LIMIT)
def starter_apply(ctx: Context, data: Starter) -> dict[str, Any]:
    """Begin from a starter catalogue: its extra fields, categories and items (as drafts, priced in TZS to check
    before publishing). What the place already has is left as it is, so applying it again adds nothing."""
    return items.apply_starter(ctx, data.code, data.inventory)


OPERATIONS = [inventory_list, inventory_create, inventory_update, inventory_remove, category_list, category_create,
              category_update, category_remove, field_list, field_create, field_update, field_remove, item_list,
              item_show, item_create, item_update, item_publish, item_archive, item_duplicate, item_remove,
              picture_upload, media_upload, upload_finish, picture_links, variant_create, variant_update, variant_remove,
              price_history,
              deliverable_upload, deliverable_create, deliverable_remove, keys_add, stock_move, stock_count,
              stock_transfer, stock_ledger, stock_batches, stock_expiring, stock_value, item_import, item_export,
              starter_list, starter_apply, booking_list]
