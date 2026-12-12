"""A place's inventories, their category trees, and the extra fields its items carry.

Every place has a main inventory, made the first time it is needed; it can be renamed but not removed. Another
inventory may be removed only while it holds no items; its categories go with it. Removing a category never removes
anything: its sub-categories and items move up into its parent.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from .ports import now, refusals, require_entitled, store


def main(container_id: UUID) -> e.Inventory:
    """The place's main inventory, made if it does not exist yet."""
    s = store()
    found = s.inventories.get(rules.main_inventory_id(container_id))
    if found is None:
        at = now()
        found = e.Inventory(id=rules.main_inventory_id(container_id), container_id=container_id, name="Main",
                            main=True, created_at=at, updated_at=at)
        s.inventories.add(found)
    return found


def inventories(ctx: Context) -> list[e.Inventory]:
    main(ctx.container.id)
    return store().inventories.of(ctx.container.id)


def inventory(ctx: Context, inventory_id: UUID | None) -> e.Inventory:
    """An inventory of the place; the main one when none is named."""
    if inventory_id is None:
        return main(ctx.container.id)
    found = store().inventories.get(inventory_id)
    if found is None and inventory_id == rules.main_inventory_id(ctx.container.id):
        found = main(ctx.container.id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="inventory_not_found")
    return found


def _name_free(ctx: Context, name: str, but: UUID | None = None) -> None:
    if any(i.name.lower() == name.lower() and i.id != but for i in inventories(ctx)):
        raise Conflict(code="inventory_name_taken")


def create_inventory(ctx: Context, name: Any, position: int = 0) -> e.Inventory:
    require_entitled(ctx)
    with refusals():
        name = rules.text(name, "name", 100, required=True)
    _name_free(ctx, name)
    if len(inventories(ctx)) >= rules.MAX_INVENTORIES:
        raise Conflict(code="too_many_inventories")
    at = now()
    found = e.Inventory(id=new_id(), container_id=ctx.container.id, name=name, position=max(position, 0),
                        created_at=at, updated_at=at)
    store().inventories.add(found)
    return found


def update_inventory(ctx: Context, inventory_id: UUID, name: Any = None, position: int | None = None) -> e.Inventory:
    found = inventory(ctx, inventory_id)
    if name is not None:
        with refusals():
            found.name = rules.text(name, "name", 100, required=True)
        _name_free(ctx, found.name, found.id)
    if position is not None:
        found.position = max(position, 0)
    found.updated_at = now()
    store().inventories.save(found)
    return found


def remove_inventory(ctx: Context, inventory_id: UUID) -> None:
    found = inventory(ctx, inventory_id)
    if found.main:
        raise Conflict(code="main_inventory")
    if store().items.of_inventory(found.id):
        raise Conflict(code="inventory_not_empty")
    store().inventories.delete(found.id)


def category(ctx: Context, category_id: UUID) -> e.Category:
    found = store().categories.get(category_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="item_category_not_found")
    return found


def categories(ctx: Context, inventory_id: UUID | None = None) -> list[e.Category]:
    return store().categories.of(ctx.container.id, inventory(ctx, inventory_id).id if inventory_id else None)


def _parents(cats: list[e.Category]) -> dict[UUID, UUID | None]:
    return {c.id: c.parent_id for c in cats}


def _height(cat_id: UUID, cats: list[e.Category]) -> int:
    """Levels in the subtree under a category, itself counted."""
    children: dict[UUID, list[UUID]] = {}
    for c in cats:
        if c.parent_id is not None:
            children.setdefault(c.parent_id, []).append(c.id)
    level, at, seen = 0, [cat_id], set()
    while at:
        level += 1
        seen.update(at)
        at = [k for x in at for k in children.get(x, []) if k not in seen]
    return level


def _place_category(ctx: Context, cat: e.Category, parent: UUID | None, cats: list[e.Category]) -> None:
    if parent is not None:
        above = category(ctx, parent)
        if above.inventory_id != cat.inventory_id:
            raise Conflict(code="category_other_inventory")
    if not rules.depth_ok(parent, _parents(cats), moving=cat.id, below=_height(cat.id, cats)):
        raise Conflict(code="category_too_deep")
    if any(c.name.lower() == cat.name.lower() and c.parent_id == parent and c.id != cat.id for c in cats):
        raise Conflict(code="category_name_taken")


def create_category(ctx: Context, name: Any, inventory_id: UUID | None = None, parent: UUID | None = None,
                    position: int = 0) -> e.Category:
    require_entitled(ctx)
    inv = inventory(ctx, inventory_id) if inventory_id or parent is None else category(ctx, parent)
    inv_id = inv.id if isinstance(inv, e.Inventory) else inv.inventory_id
    with refusals():
        name = rules.text(name, "name", 100, required=True)
    cats = store().categories.of(ctx.container.id, inv_id)
    if len(store().categories.of(ctx.container.id)) >= rules.MAX_CATEGORIES:
        raise Conflict(code="too_many_categories")
    cat = e.Category(id=new_id(), container_id=ctx.container.id, inventory_id=inv_id, name=name, parent_id=parent,
                     position=max(position, 0), created_at=now())
    _place_category(ctx, cat, parent, cats)
    store().categories.add(cat)
    return cat


def update_category(ctx: Context, category_id: UUID, given: dict[str, Any]) -> e.Category:
    cat = category(ctx, category_id)
    if "name" in given:
        with refusals():
            cat.name = rules.text(given["name"], "name", 100, required=True)
    if "position" in given and given["position"] is not None:
        cat.position = max(int(given["position"]), 0)
    parent = given["parent"] if "parent" in given else cat.parent_id
    _place_category(ctx, cat, parent, store().categories.of(ctx.container.id, cat.inventory_id))
    cat.parent_id = parent
    store().categories.save(cat)
    return cat


def remove_category(ctx: Context, category_id: UUID) -> tuple[int, int]:
    return store().categories.delete(category(ctx, category_id).id)


def fields(ctx: Context) -> list[e.Field]:
    return store().fields.of(ctx.container.id)


def field(ctx: Context, field_id: UUID) -> e.Field:
    found = store().fields.get(field_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="field_not_found")
    return found


def create_field(ctx: Context, given: dict[str, Any]) -> e.Field:
    require_entitled(ctx)
    with refusals():
        key, label, kind, choices = rules.field_def(given.get("key"), given.get("label"), given.get("kind", e.TEXT),
                                                    given.get("choices"))
    existing = fields(ctx)
    if any(f.key == key for f in existing):
        raise Conflict(code="field_key_taken")
    if len(existing) >= rules.MAX_FIELDS:
        raise Conflict(code="too_many_fields")
    found = e.Field(id=new_id(), container_id=ctx.container.id, key=key, label=label, kind=kind, choices=choices,
                    required=bool(given.get("required")), position=max(int(given.get("position") or 0), 0))
    store().fields.add(found)
    return found


def update_field(ctx: Context, field_id: UUID, given: dict[str, Any]) -> e.Field:
    """A field's label, choices, whether it is required and its place in the list; its key and kind stay, since
    items already hold values for them."""
    found = field(ctx, field_id)
    with refusals():
        _, found.label, _, choices = rules.field_def(found.key, given.get("label", found.label), found.kind,
                                                     given.get("choices", found.choices))
    found.choices = choices
    if given.get("required") is not None:
        found.required = bool(given["required"])
    if given.get("position") is not None:
        found.position = max(int(given["position"]), 0)
    store().fields.save(found)
    return found


def remove_field(ctx: Context, field_id: UUID) -> None:
    """Remove a field. Items keep the values they held until they are next changed."""
    store().fields.delete(field(ctx, field_id).id)
