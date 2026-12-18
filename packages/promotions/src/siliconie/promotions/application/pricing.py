"""Pricing what a buyer takes from one place, and counting each promotion used until what used it is called off."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, new_id

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import as_uuid, now, refusals, store


def lines_of(given: list[dict[str, Any]]) -> list[rules.Line]:
    return [rules.Line(key=str(x["key"]), item=str(x.get("item") or ""),
                       categories=[str(c) for c in x.get("categories") or []],
                       quantity=Decimal(str(x["quantity"])), unit_price=Decimal(str(x["unit_price"])))
            for x in given]


def price(place: Any, buyer: UUID | None, currency: str, lines: list[dict[str, Any]], code: str = ""
          ) -> rules.Priced:
    """Price lines of one place: ``[{"key", "item", "categories", "quantity", "unit_price"}]``."""
    s = store()
    found = s.promotions.of(as_uuid(place))
    used = s.redemptions.counted(buyer, [p.id for p in found]) if buyer is not None else {}
    with refusals():
        return rules.price(found, lines_of(lines), currency, now(), code=code, used=used)


def redeem(there: Context, reference: str, person: UUID | None, applied: dict[Any, Any]) -> None:
    """Count each promotion used by ``reference``, checking again that each still has uses left."""
    s = store()
    for promotion_id, amount in applied.items():
        p = s.promotions.locked(as_uuid(promotion_id))
        if p is None:
            continue
        if p.max_uses is not None and p.uses >= p.max_uses:
            raise Conflict(code="promotion_code_used_up" if p.kind == e.CODE else "promotion_ended")
        if person is not None and p.max_per_person is not None:
            if s.redemptions.counted(person, [p.id]).get(p.id, 0) >= p.max_per_person:
                raise Conflict(code="promotion_code_used" if p.kind == e.CODE else "promotion_ended")
        p.uses += 1
        s.promotions.save(p)
        value = rules.cents(Decimal(str(amount or 0)))
        s.redemptions.add(e.Redemption(id=new_id(), promotion_id=p.id, container_id=p.container_id,
                                       reference=reference, amount=value, person=person, at=now()))
        there.emit(ev.PromotionUsed(promotion=p.id, container=p.container_id, reference=reference,
                                    amount=str(value), person=person))


def release(reference: str) -> int:
    """What ``reference`` used is given back, such as when its order was called off."""
    s = store()
    held = s.redemptions.held_for(reference)
    for r in held:
        r.status, r.released_at = e.RELEASED, now()
        s.redemptions.save(r)
        p = s.promotions.locked(r.promotion_id)
        if p is not None and p.uses > 0:
            p.uses -= 1
            s.promotions.save(p)
    return len(held)


def deals(place: Any) -> list[e.Promotion]:
    """A place's sales on now, for showing them where it sells."""
    at = now()
    return [p for p in store().promotions.of(as_uuid(place)) if p.kind == e.SALE and rules.status(p, at) == "live"]
