"""Items and their variants: make, change, publish, archive, duplicate and remove them, and keep every price change.

An item starts as a draft. Publishing makes it active, so it may be listed and sold; a digital item needs something
to hand over first. An item with stock movements or handed-out deliverables is archived rather than removed.

When an item's options change, its variants follow: a new option gives each variant its first value, a removed one
is dropped. Two variants may never name the same options.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import catalogue
from . import events as ev
from .ports import now, refusals, require_entitled, store

PICTURE = "inventory.picture"
PICTURE_LIMITS = (10, ["image/*"])
VIDEO = "inventory.video"
VIDEO_LIMITS = (200, ["video/*"])
PRICE_FIELDS = ("base_price", "discount_percent", "tax_rate", "transport")
ITEM_FIELDS = ("title", "kind", "inventory", "category", "description", "currency", "pictures", "tags", "brand",
               "unit", "attributes", "options", "tracked", "batches", "components", "details", "media")
VARIANT_FIELDS = ("options", "sku", "barcode", *PRICE_FIELDS, "cost", "active", "position", "reorder_level",
                  "picture")


def find(ctx: Context, item_id: UUID) -> e.Item:
    """An item of the place in ``ctx``."""
    item = store().items.get(item_id)
    if item is None or item.container_id != ctx.container.id:
        raise NotFound(code="item_not_found")
    return item


def variant(ctx: Context, variant_id: UUID) -> e.Variant:
    found = store().variants.get(variant_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="variant_not_found")
    return found


def _pictures(ctx: Context, given: Any) -> list[str]:
    """Stored pictures of this place, uploaded for items and ready."""
    from siliconie.storage.interface import api as storage

    if given in (None, ""):
        return []
    if not isinstance(given, list) or len(given) > rules.MAX_PICTURES:
        raise Invalid(fields={"pictures": "too_many" if isinstance(given, list) else "invalid"})
    out: list[str] = []
    for raw in given:
        try:
            fid = UUID(str(raw))
        except ValueError:
            raise Invalid(fields={"pictures": "invalid"}) from None
        f = storage.file(ctx, fid)
        if f is None or f["purpose"] != PICTURE or f["status"] != "ready":
            raise Invalid(fields={"pictures": "not_found"})
        if str(fid) not in out:
            out.append(str(fid))
    return out


def _media(ctx: Context, given: Any) -> list[dict[str, Any]]:
    """An item's media: this place's finished uploads for items, each a picture or a video."""
    from siliconie.storage.interface import api as storage

    with refusals():
        found = rules.media(given)
    for m in found:
        f = storage.file(ctx, UUID(m["file"]))
        if f is None or f["purpose"] not in (PICTURE, VIDEO) or f["status"] != "ready":
            raise Invalid(fields={"media": "not_found"})
        m["kind"] = rules.VIDEO if f["purpose"] == VIDEO else rules.IMAGE
    if sum(1 for m in found if m["kind"] == rules.IMAGE) > rules.MAX_PICTURES:
        raise Invalid(fields={"media": "too_many"})
    return found


def _components(ctx: Context, item: e.Item, given: Any) -> list[dict[str, Any]]:
    """A bundle's parts: active variants of other items of the place that are not bundles themselves."""
    if given in (None, ""):
        return []
    if not isinstance(given, list) or len(given) > rules.MAX_COMPONENTS:
        raise Invalid(fields={"components": "too_many" if isinstance(given, list) else "invalid"})
    out: list[dict[str, Any]] = []
    seen: set[UUID] = set()
    for i, raw in enumerate(given):
        if not isinstance(raw, dict):
            raise Invalid(fields={f"components.{i}": "invalid"})
        try:
            vid = UUID(str(raw.get("variant")))
        except ValueError:
            raise Invalid(fields={f"components.{i}.variant": "invalid"}) from None
        v = store().variants.get(vid)
        part = store().items.get(v.item_id) if v is not None else None
        if v is None or part is None or v.container_id != ctx.container.id:
            raise Invalid(fields={f"components.{i}.variant": "not_found"})
        if part.id == item.id or part.bundle:
            raise Invalid(fields={f"components.{i}.variant": "invalid_component"})
        if vid in seen:
            raise Invalid(fields={f"components.{i}.variant": "duplicate"})
        seen.add(vid)
        with refusals():
            q = rules.quantity(raw.get("quantity", 1), f"components.{i}.quantity")
        out.append({"variant": str(vid), "quantity": str(q)})
    return out


def _apply(ctx: Context, item: e.Item, given: dict[str, Any]) -> None:
    """Change an item by what was given (a missing key keeps its value)."""
    with refusals():
        if "title" in given:
            item.title = rules.text(given["title"], "title", 200, required=True)
        if "kind" in given:
            item.kind = rules.kind(given["kind"])
        if "description" in given:
            item.description = rules.text(given["description"], "description", 20000)
        if "currency" in given and given["currency"]:
            item.currency = rules.currency(given["currency"])
        if "tags" in given:
            item.tags = rules.tags(given["tags"])
        if "brand" in given:
            item.brand = rules.text(given["brand"], "brand", 100)
        if "unit" in given:
            item.unit = rules.text(given["unit"], "unit", 32)
        if "attributes" in given or "kind" in given:
            fields = catalogue.fields(ctx)
            known = {f.key for f in fields}
            kept = {k: v for k, v in item.attributes.items() if k in known}
            item.attributes = rules.attributes(fields, given.get("attributes") or {}, partial=kept)
        if "details" in given or "kind" in given:
            item.details = rules.details(item.kind, given.get("details", item.details))
        if "options" in given:
            item.options = rules.options(given["options"])
        if "batches" in given:
            item.batches = bool(given["batches"])
        if "tracked" in given:
            item.tracked = bool(given["tracked"])
    if "inventory" in given:
        item.inventory_id = catalogue.inventory(ctx, given["inventory"]).id
    if "category" in given:
        item.category_id = given["category"]
    if item.category_id is not None:
        cat = catalogue.category(ctx, item.category_id)
        if cat.inventory_id != item.inventory_id:
            raise Invalid(fields={"category": "category_other_inventory"})
    if "media" in given:
        item.media = _media(ctx, given["media"])
        item.pictures = [m["file"] for m in item.media if m["kind"] == rules.IMAGE][:rules.MAX_PICTURES]
    elif "pictures" in given:
        item.pictures = _pictures(ctx, given["pictures"])
        kept = {m["file"]: m for m in item.media}  # a picture keeps its caption and match; videos stay
        item.media = ([kept.get(f) or {"file": f, "kind": rules.IMAGE, "caption": "", "alt": "", "match": {}}
                       for f in item.pictures] + [m for m in item.media if m["kind"] == rules.VIDEO])
    if "components" in given:
        item.components = _components(ctx, item, given["components"])
    if item.bundle:
        item.tracked = item.batches = False  # a bundle's stock is its parts'
    if item.batches:
        item.tracked = True
    if item.kind in (e.DIGITAL, e.SERVICE):
        item.tracked = item.batches = False


def _price(v: e.Variant, given: dict[str, Any], field: str = "") -> bool:
    """Set a variant's price parts and cost from what was given. Answers whether anything changed."""
    before = (v.base_price, v.discount_percent, v.tax_rate, v.transport, v.cost)
    with refusals():
        if "base_price" in given:
            v.base_price = rules.money(given["base_price"], f"{field}base_price")
        if "discount_percent" in given:
            v.discount_percent = rules.percent(given["discount_percent"], f"{field}discount_percent")
        if "tax_rate" in given:
            v.tax_rate = rules.percent(given["tax_rate"], f"{field}tax_rate")
        if "transport" in given:
            v.transport = rules.money(given["transport"], f"{field}transport")
        if "cost" in given:
            v.cost = rules.money(given["cost"], f"{field}cost", optional=True)
    v.price = rules.total(v.base_price, v.discount_percent, v.tax_rate, v.transport)
    return before != (v.base_price, v.discount_percent, v.tax_rate, v.transport, v.cost)


def _record_price(ctx: Context, item: e.Item, v: e.Variant, previous: Any, note: str = "") -> None:
    store().prices.add(e.PriceChange(id=new_id(), variant_id=v.id, container_id=v.container_id,
                                     base_price=v.base_price, discount_percent=v.discount_percent,
                                     tax_rate=v.tax_rate, transport=v.transport, price=v.price, cost=v.cost,
                                     by=ctx.actor.id if ctx.actor else None, at=now(), note=note[:200]))
    if previous is not None and previous != v.price:
        ctx.emit(ev.PriceChanged(variant=v.id, item=item.id, container=item.container_id, price=str(v.price),
                                 previous=str(previous), currency=item.currency))


def _set_variant(ctx: Context, item: e.Item, v: e.Variant, given: dict[str, Any], field: str = "") -> bool:
    """Apply a variant's fields; answers whether its price or cost changed."""
    with refusals():
        if "options" in given or not v.options:
            v.options = rules.variant_options(item.options, given.get("options", v.options), f"{field}options")
        if "sku" in given:
            v.sku = rules.text(given["sku"], f"{field}sku", 64)
        if "barcode" in given:
            v.barcode = rules.text(given["barcode"], f"{field}barcode", 64)
        if "reorder_level" in given:
            r = given["reorder_level"]
            v.reorder_level = None if r in (None, "") else rules.quantity(r, f"{field}reorder_level",
                                                                          allow_zero=True)
    if "picture" in given:
        try:
            v.picture = (_pictures(ctx, [given["picture"]]) if given["picture"] else [""])[0]
        except Invalid:
            raise Invalid(fields={f"{field}picture": "not_found"}) from None
    if given.get("active") is not None:
        v.active = bool(given["active"])
    if given.get("position") is not None:
        v.position = max(int(given["position"]), 0)
    if v.sku and store().variants.sku_taken(item.inventory_id, v.sku, but=v.id):
        raise Invalid(fields={f"{field}sku": "sku_taken"})
    return _price(v, given, field)


def _no_twins(variants: list[e.Variant]) -> None:
    seen = set()
    for v in variants:
        key = tuple(sorted(v.options.items()))
        if key in seen:
            raise Conflict(code="variant_duplicate")
        seen.add(key)


def _follow_options(item: e.Item, variants: list[e.Variant]) -> list[e.Variant]:
    """Make variants fit the item's options: new options take their first value, removed ones are dropped."""
    changed = []
    for v in variants:
        fitted = {o["name"]: (v.options.get(o["name"]) if v.options.get(o["name"]) in o["values"]
                              else o["values"][0]) for o in item.options}
        if fitted != v.options:
            v.options = fitted
            changed.append(v)
    _no_twins(variants)
    return changed


def _opening(ctx: Context, item: e.Item, v: e.Variant, given: dict[str, Any], field: str) -> None:
    raw = given.get("opening")
    if raw in (None, "", 0, "0") or not item.tracked:
        return
    from . import stock

    with refusals():
        q = rules.quantity(raw, f"{field}opening")
    stock.move(ctx, v.id, e.OPENING, q, note="", lot=given.get("lot"), expiry=given.get("expiry_date"))


def create(ctx: Context, given: dict[str, Any], variants: list[dict[str, Any]] | None = None) -> e.Item:
    """Make an item, a draft, with its variants (one default variant from the top-level price when none are
    given)."""
    require_entitled(ctx)
    at = now()
    item = e.Item(id=new_id(), container_id=ctx.container.id, inventory_id=catalogue.main(ctx.container.id).id,
                  title="", kind=e.PHYSICAL, currency=str(ctx.settings("inventory.currency") or "TZS"),
                  created_by=ctx.actor.id, created_at=at, updated_at=at)
    _apply(ctx, item, given)
    if not item.title:
        raise Invalid(fields={"title": "required"})
    store().items.add(item)
    wanted = variants or [given]
    if len(wanted) > rules.MAX_VARIANTS:
        raise Invalid(fields={"variants": "too_many"})
    made: list[e.Variant] = []
    for i, raw in enumerate(wanted):
        field = f"variants.{i}." if variants else ""
        v = e.Variant(id=new_id(), item_id=item.id, container_id=item.container_id, default=i == 0, position=i)
        _set_variant(ctx, item, v, {k: raw[k] for k in VARIANT_FIELDS if k in raw}, field)
        _no_twins([*made, v])
        store().variants.add(v)
        _record_price(ctx, item, v, None)
        made.append(v)
        _opening(ctx, item, v, raw, field)
    return item


def update(ctx: Context, item_id: UUID, given: dict[str, Any]) -> e.Item:
    """Change an item. What is not given stays; the default variant's price may be given at the top level."""
    item = find(ctx, item_id)
    was_inventory, was_tracked = item.inventory_id, item.tracked
    _apply(ctx, item, given)
    if not item.title:
        raise Invalid(fields={"title": "required"})
    s = store()
    variants = s.variants.of(item.id)
    if was_tracked and not item.tracked and any(v.on_hand or v.reserved for v in variants):
        raise Conflict(code="stock_on_hand")
    if "options" in given:
        for v in _follow_options(item, variants):
            s.variants.save(v)
    if item.inventory_id != was_inventory:
        for v in variants:
            if v.sku and s.variants.sku_taken(item.inventory_id, v.sku, but=v.id):
                raise Invalid(fields={"inventory": "sku_taken"})
        s.variants.move(item.id, item.inventory_id)
    item.updated_at = now()
    s.items.save(item)
    top = {k: given[k] for k in (*PRICE_FIELDS, "cost", "sku", "barcode", "reorder_level") if k in given}
    if top and variants:
        update_variant(ctx, variants[0].id, top, emit=False)
    ctx.emit(ev.ItemChanged(item=item.id, container=item.container_id, status=item.status))
    return item


def publish(ctx: Context, item_id: UUID) -> e.Item:
    """Make an item active, so it may be listed and sold."""
    require_entitled(ctx)
    item = find(ctx, item_id)
    s = store()
    if not any(v.active for v in s.variants.of(item.id)):
        raise Conflict(code="item_without_variant")
    if item.kind == e.DIGITAL and not s.deliverables.of(item.id):
        raise Conflict(code="digital_without_deliverable")
    if item.status != e.ACTIVE:
        item.status, item.published_at = e.ACTIVE, now()
        item.updated_at = item.published_at
        s.items.save(item)
        ctx.emit(ev.ItemPublished(item=item.id, container=item.container_id, kind=item.kind, title=item.title))
    return item


def archive(ctx: Context, item_id: UUID) -> e.Item:
    """Take an item off sale. It keeps its stock and history, and may be published again."""
    item = find(ctx, item_id)
    if item.status != e.ARCHIVED:
        item.status, item.updated_at = e.ARCHIVED, now()
        store().items.save(item)
        ctx.emit(ev.ItemArchived(item=item.id, container=item.container_id))
    return item


def remove(ctx: Context, item_id: UUID) -> None:
    """Remove a draft that never moved stock or handed anything out; anything else is archived instead."""
    item = find(ctx, item_id)
    s = store()
    if item.status != e.DRAFT:
        raise Conflict(code="item_not_draft")
    if s.movements.any_for(item.id) or s.grants.any_for(item.id):
        raise Conflict(code="item_has_history")
    if any(s.variants.used_in_bundles(v.id) for v in s.variants.of(item.id)):
        raise Conflict(code="variant_in_bundle")
    s.items.delete(item.id)


def duplicate(ctx: Context, item_id: UUID) -> e.Item:
    """A draft copy of an item: its variants without SKUs or stock, its deliverables without keys."""
    require_entitled(ctx)
    item = find(ctx, item_id)
    s = store()
    at = now()
    copy = e.Item(**{**item.__dict__, "id": new_id(), "title": f"{item.title} (copy)"[:200], "status": e.DRAFT,
                     "created_by": ctx.actor.id, "created_at": at, "updated_at": at, "published_at": None})
    s.items.add(copy)
    for v in s.variants.of(item.id):
        nv = e.Variant(**{**v.__dict__, "id": new_id(), "item_id": copy.id, "sku": "", "on_hand": e.ZERO,
                          "reserved": e.ZERO, "alerted": e.OK})
        s.variants.add(nv)
        _record_price(ctx, copy, nv, None, note="copied")
    for d in s.deliverables.of(item.id):
        s.deliverables.add(e.Deliverable(**{**d.__dict__, "id": new_id(), "item_id": copy.id, "variant_id": None}))
    return copy


def create_variant(ctx: Context, item_id: UUID, given: dict[str, Any]) -> e.Variant:
    item = find(ctx, item_id)
    s = store()
    existing = s.variants.of(item.id)
    if len(existing) >= rules.MAX_VARIANTS:
        raise Conflict(code="too_many_variants")
    if not item.options:
        raise Conflict(code="item_without_options")
    v = e.Variant(id=new_id(), item_id=item.id, container_id=item.container_id, default=not existing,
                  position=len(existing))
    if existing and not any(k in given for k in PRICE_FIELDS):  # a new size costs what the default does
        base = existing[0]
        v.base_price, v.discount_percent, v.tax_rate, v.transport = (base.base_price, base.discount_percent,
                                                                     base.tax_rate, base.transport)
    _set_variant(ctx, item, v, {k: given[k] for k in VARIANT_FIELDS if k in given})
    _no_twins([*existing, v])
    s.variants.add(v)
    _record_price(ctx, item, v, None)
    _opening(ctx, item, v, given, "")
    ctx.emit(ev.ItemChanged(item=item.id, container=item.container_id, status=item.status))
    return v


def update_variant(ctx: Context, variant_id: UUID, given: dict[str, Any], *, emit: bool = True) -> e.Variant:
    v = variant(ctx, variant_id)
    item = find(ctx, v.item_id)
    previous = v.price
    changed = _set_variant(ctx, item, v, {k: given[k] for k in VARIANT_FIELDS if k in given})
    s = store()
    others = [x for x in s.variants.of(item.id) if x.id != v.id]
    _no_twins([*others, v])
    if not v.active and not any(x.active for x in others):
        raise Conflict(code="item_without_variant")
    s.variants.save(v)
    if changed:
        _record_price(ctx, item, v, previous, note=str(given.get("note") or ""))
    if emit:
        ctx.emit(ev.ItemChanged(item=item.id, container=item.container_id, status=item.status))
    return v


def remove_variant(ctx: Context, variant_id: UUID) -> None:
    """Remove a variant that never moved stock and is in no bundle; the item keeps at least one."""
    v = variant(ctx, variant_id)
    s = store()
    others = [x for x in s.variants.of(v.item_id) if x.id != v.id]
    if not others:
        raise Conflict(code="last_variant")
    if s.movements.page(v.id, None, 1) or s.variants.used_in_bundles(v.id):
        raise Conflict(code="variant_has_history")
    s.variants.delete(v.id)
    if v.default:
        others[0].default = True
        s.variants.save(others[0])


def prices(ctx: Context, variant_id: UUID) -> list[e.PriceChange]:
    return store().prices.of(variant(ctx, variant_id).id)


def picture_upload(ctx: Context, name: str, content_type: str, size: int) -> tuple[dict, dict]:
    from siliconie.storage.interface import api as storage

    require_entitled(ctx)
    return storage.start(ctx, name, content_type, size, purpose=PICTURE, person=ctx.actor.id,
                         default=PICTURE_LIMITS)


def media_upload(ctx: Context, name: str, content_type: str, size: int) -> tuple[dict, dict]:
    """A picture or a video for items: each kind with its own limits."""
    from siliconie.storage.interface import api as storage

    require_entitled(ctx)
    video = str(content_type or "").lower().startswith("video/")
    return storage.start(ctx, name, content_type, size, purpose=VIDEO if video else PICTURE, person=ctx.actor.id,
                         default=VIDEO_LIMITS if video else PICTURE_LIMITS)


def finish_upload(ctx: Context, file_id: UUID, purposes: tuple[str, ...]) -> dict[str, Any]:
    from siliconie.storage.interface import api as storage

    f = storage.file(ctx, file_id)
    if f is None or f["purpose"] not in purposes or f["created_by"] != ctx.actor.id:
        raise NotFound(code="file_not_found")
    return storage.finish(ctx, f["id"])



def picture_links(ctx: Context, file_ids: list[UUID]) -> dict[str, str]:
    """Links to this place's item pictures and videos, by file id; others are left out."""
    from siliconie.storage.interface import api as storage

    if len(file_ids) > 100:
        raise Invalid(fields={"files": "too_many"})
    out: dict[str, str] = {}
    for file_id in dict.fromkeys(file_ids):
        f = storage.file(ctx, file_id)
        if f is None or f["purpose"] not in (PICTURE, VIDEO) or f.get("status") != "ready":
            continue
        out[str(file_id)] = storage.link(ctx, file_id)["url"]
    return out

# Importing and exporting rows, such as a spreadsheet's.

ROW_FIELDS = ("title", "kind", "category", "sku", "barcode", "brand", "unit", "description", "tags", "currency",
              "base_price", "discount_percent", "tax_rate", "transport", "cost", "tracked", "on_hand",
              "reorder_level")


def _category_path(ctx: Context, inventory_id: UUID, path: str, cache: dict[str, UUID]) -> UUID | None:
    """The category a path such as "Drinks / Soft drinks" names, made where it does not exist yet."""
    parts = [p.strip() for p in path.replace(">", "/").split("/") if p.strip()]
    parent: UUID | None = None
    so_far = ""
    for part in parts:
        so_far = f"{so_far}/{part.lower()}"
        if so_far not in cache:
            found = next((c for c in store().categories.of(ctx.container.id, inventory_id)
                          if c.parent_id == parent and c.name.lower() == part.lower()), None)
            if found is None:
                found = catalogue.create_category(ctx, part, inventory_id=inventory_id if parent is None else None,
                                                  parent=parent)
            cache[so_far] = found.id
        parent = cache[so_far]
    return parent


def import_rows(ctx: Context, rows: list[dict[str, Any]], inventory_id: UUID | None, existing: str) -> dict:
    """Make items from rows, one variant each. A row whose SKU is already in the inventory updates that item when
    ``existing`` is ``update``, or is skipped when ``skip``. Answers what happened, and each refused row's
    errors."""
    require_entitled(ctx)
    inv = catalogue.inventory(ctx, inventory_id)
    s = store()
    made = changed = skipped = 0
    errors: list[dict[str, Any]] = []
    cache: dict[str, UUID] = {}
    for n, row in enumerate(rows):
        unknown = [k for k in row if k not in ROW_FIELDS]
        try:
            if unknown:
                raise Invalid(fields={k: "unknown_field" for k in unknown})
            given: dict[str, Any] = {k: row[k] for k in ROW_FIELDS if k in row and row[k] not in (None, "")}
            if isinstance(given.get("tags"), str):
                given["tags"] = [t for t in given["tags"].split(",") if t.strip()]
            for flag in ("tracked",):
                if isinstance(given.get(flag), str):
                    given[flag] = given[flag].strip().lower() in ("1", "true", "yes", "y")
            if given.get("category"):
                given["category"] = _category_path(ctx, inv.id, str(given["category"]), cache)
            given["inventory"] = inv.id
            match = None
            if given.get("sku"):
                for it in s.items.all_of(ctx.container.id, inv.id):
                    if any(v.sku.lower() == str(given["sku"]).lower() for v in s.variants.of(it.id)):
                        match = it
                        break
            if match is not None:
                if existing != "update":
                    skipped += 1
                    continue
                given.pop("on_hand", None)
                update(ctx, match.id, given)
                changed += 1
            else:
                if given.get("on_hand") not in (None, ""):
                    given["opening"] = given.pop("on_hand")
                create(ctx, given)
                made += 1
        except Invalid as exc:
            errors.append({"row": n, "fields": dict(exc.fields or {})})
        except (Conflict, NotFound) as exc:
            errors.append({"row": n, "code": exc.code})
        except Rejected as exc:
            errors.append({"row": n, "fields": {exc.field: exc.code}})
    return {"made": made, "updated": changed, "skipped": skipped, "errors": errors}


def export_rows(ctx: Context, inventory_id: UUID | None, costs: bool) -> list[dict[str, Any]]:
    """One row for each variant of the inventory's items, in the shape importing takes (costs only when the
    caller may see them)."""
    inv = catalogue.inventory(ctx, inventory_id)
    s = store()
    cats = {c.id: c for c in s.categories.of(ctx.container.id, inv.id)}

    def path(cid: UUID | None) -> str:
        names: list[str] = []
        while cid is not None and cid in cats and len(names) <= rules.MAX_DEPTH:
            names.insert(0, cats[cid].name)
            cid = cats[cid].parent_id
        return " / ".join(names)

    items = s.items.all_of(ctx.container.id, inv.id)
    by_item = s.variants.of_items([i.id for i in items])
    out = []
    for item in items:
        for v in by_item[item.id]:
            title = item.title if not v.options else f"{item.title} ({', '.join(v.options.values())})"
            row = {"title": title, "kind": item.kind, "category": path(item.category_id), "sku": v.sku,
                   "barcode": v.barcode, "brand": item.brand, "unit": item.unit, "description": item.description,
                   "tags": ",".join(item.tags), "currency": item.currency, "base_price": str(v.base_price),
                   "discount_percent": str(v.discount_percent), "tax_rate": str(v.tax_rate),
                   "transport": str(v.transport), "tracked": item.tracked,
                   "on_hand": rules.plain(v.on_hand) if item.tracked else "",
                   "reorder_level": "" if v.reorder_level is None else rules.plain(v.reorder_level)}
            if costs:
                row["cost"] = "" if v.cost is None else str(v.cost)
            out.append(row)
    return out


def apply_starter(ctx: Context, code: str, inventory_id: UUID | None) -> dict[str, Any]:
    """Begin from a starter catalogue: make its extra fields and categories, and its items as drafts, leaving
    out what the place already has (a field by its key, an item by its title). Answers what was made."""
    from ..domain import starters

    found = starters.STARTERS.get(str(code or ""))
    if found is None:
        raise NotFound(code="starter_not_found")
    require_entitled(ctx)
    have = {f.key for f in catalogue.fields(ctx)}
    made_fields = 0
    for f in found["fields"]:
        if f["key"] not in have:
            catalogue.create_field(ctx, f)
            made_fields += 1
    inv = catalogue.inventory(ctx, inventory_id)
    titles = {it.title.strip().lower() for it in store().items.all_of(ctx.container.id, inv.id)}
    rows = [r for r in found["rows"] if r["title"].strip().lower() not in titles]
    done = import_rows(ctx, rows, inv.id, "skip")
    return {"fields": made_fields, "items": done["made"], "skipped": len(found["rows"]) - len(rows),
            "errors": done["errors"]}
