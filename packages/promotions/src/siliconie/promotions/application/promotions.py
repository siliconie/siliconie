"""A place's promotions: made, changed, ended, and deleted while nothing has used them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from .ports import now, refusals, require_entitled, store

FIELDS = ("name", "kind", "code", "benefit", "value", "bundle_quantity", "bundle_price", "scope", "targets",
          "currency", "min_subtotal", "starts_at", "ends_at", "max_uses", "max_per_person")


def find(ctx: Context, promotion_id: Any) -> e.Promotion:
    found = store().promotions.get(promotion_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="no_such_promotion")
    return found


def _apply(p: e.Promotion, given: dict[str, Any]) -> None:
    if "name" in given:
        p.name = rules.text(given["name"], "name", 80)
    if "kind" in given:
        p.kind = str(given["kind"] or "")
    if "benefit" in given:
        p.benefit = str(given["benefit"] or "")
    if "code" in given or "kind" in given:
        raw = given.get("code", p.code)
        p.code = rules.code(raw) if p.kind == e.CODE else ""
    if "value" in given:
        p.value = rules.number(given["value"] or 0, "value")
        if p.value < 0 or p.value.as_tuple().exponent < -2:
            raise rules.Rejected("value", "invalid_amount")
    if "bundle_quantity" in given:
        p.bundle_quantity = rules.count(given["bundle_quantity"], "bundle_quantity", 2, 100) or 0
    if "bundle_price" in given:
        p.bundle_price = rules.money(given["bundle_price"], "bundle_price")
    if "scope" in given:
        p.scope = str(given["scope"] or e.ALL)
    if "targets" in given or "scope" in given:
        p.targets = rules.targets(p.scope, given.get("targets", p.targets))
    if "currency" in given:
        p.currency = rules.currency(given["currency"])
    if "min_subtotal" in given:
        p.min_subtotal = rules.money(given["min_subtotal"], "min_subtotal")
    for key in ("starts_at", "ends_at"):
        if key in given:
            setattr(p, key, given[key])
    if "max_uses" in given:
        p.max_uses = rules.count(given["max_uses"], "max_uses", 1, 10_000_000)
    if "max_per_person" in given:
        p.max_per_person = rules.count(given["max_per_person"], "max_per_person", 1, 10_000)
    if p.benefit != e.BUNDLE:
        p.bundle_quantity, p.bundle_price = 0, e.ZERO
    if p.benefit in (e.BUNDLE, e.FREE_DELIVERY):
        p.value = e.ZERO
    rules.check(p)


def _code_free(p: e.Promotion) -> None:
    if p.kind != e.CODE:
        return
    other = store().promotions.by_code(p.container_id, p.code)
    if other is not None and other.id != p.id:
        raise Conflict(code="promotion_code_taken")


def create(ctx: Context, given: dict[str, Any]) -> e.Promotion:
    require_entitled(ctx)
    at = now()
    p = e.Promotion(id=new_id(), container_id=ctx.container.id, kind=e.SALE, benefit=e.PERCENT,
                    created_by=ctx.actor.id, created_at=at, updated_at=at)
    with refusals():
        _apply(p, {"kind": e.SALE, "benefit": e.PERCENT, **given})
    _code_free(p)
    store().promotions.add(p)
    return p


def update(ctx: Context, promotion_id: UUID, given: dict[str, Any]) -> e.Promotion:
    require_entitled(ctx)
    p = find(ctx, promotion_id)
    if not p.active:
        raise Conflict(code="promotion_ended")
    with refusals():
        _apply(p, given)
    _code_free(p)
    p.updated_at = now()
    store().promotions.save(p)
    return p


def end(ctx: Context, promotion_id: UUID) -> e.Promotion:
    """Stop it now. Orders that used it keep what it took off."""
    p = find(ctx, promotion_id)
    p.active, p.updated_at = False, now()
    store().promotions.save(p)
    return p


def delete(ctx: Context, promotion_id: UUID) -> None:
    p = find(ctx, promotion_id)
    if store().redemptions.any_of(p.id):
        raise Conflict(code="promotion_used")
    store().promotions.delete(p.id)


def listed(ctx: Context, state: str, after: str | None, limit: int) -> list[e.Promotion]:
    found = store().promotions.page(ctx.container.id, after, limit)
    at = now()
    return [p for p in found if not state or rules.status(p, at) == state]
