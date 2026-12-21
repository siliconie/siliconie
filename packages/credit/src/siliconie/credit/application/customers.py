"""A place's customers: who they are, how much credit they have, and the person behind them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, new_id, types

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, person_of, store

EDITABLE = ("name", "phone", "email", "notes")


def get(ctx: Context, customer_id: Any, *, lock: bool = False) -> e.Customer:
    s, key = store(), as_uuid(customer_id, "no_such_customer")
    found = s.customers.locked(key) if lock else s.customers.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_customer")
    return found


def _clean(given: dict[str, Any]) -> dict[str, str]:
    checks = {"name": lambda v: rules.text(v, "name", 120, required=True), "phone": rules.phone, "email": rules.email,
              "notes": lambda v: rules.text(v, "notes", 1000, lines=True)}
    return {k: checks[k](given[k]) for k in EDITABLE if k in given}


def _holder(ctx: Context, handle: str, customer_id: UUID | None = None) -> UUID | None:
    """The person with a handle; empty for nobody."""
    name = handle.strip().lstrip("@").lower()
    if not name:
        return None
    held = identity.holder_of(name)
    if held is None or held.kind not in types.kinds("person"):
        raise Rejected("handle", "unknown")
    other = store().customers.of_person_in(ctx.container.id, held.id)
    if other is not None and other.id != customer_id:
        raise Rejected("handle", "credit_person_taken")
    return held.id


def create(ctx: Context, given: dict[str, Any], *, handle: str = "", limit: Any = 0) -> e.Customer:
    made = e.Customer(id=new_id(), container_id=ctx.container.id, person_id=_holder(ctx, handle),
                      limit=rules.amount(limit, "limit", zero=True), created_by=person_of(ctx), created_at=now(),
                      updated_at=now(), **_clean({"name": "", **given}))
    store().customers.add(made)
    return made


def _saved(c: e.Customer) -> e.Customer:
    c.updated_at = now()
    store().customers.save(c)
    return c


def update(ctx: Context, customer_id: Any, given: dict[str, Any]) -> e.Customer:
    """``handle`` links the person who may see what they owe; an empty one unlinks them."""
    c = get(ctx, customer_id, lock=True)
    for k, v in _clean(given).items():
        setattr(c, k, v)
    if "handle" in given:
        c.person_id = _holder(ctx, given["handle"], c.id)
    return _saved(c)


def set_limit(ctx: Context, customer_id: Any, limit: Any) -> e.Customer:
    """Below what they owe is fine: they take no more until they are under it again."""
    c = get(ctx, customer_id, lock=True)
    c.limit = rules.amount(limit, "limit", zero=True)
    return _saved(c)


def freeze(ctx: Context, customer_id: Any, frozen: bool) -> e.Customer:
    c = get(ctx, customer_id, lock=True)
    c.frozen = bool(frozen)
    return _saved(c)


def close(ctx: Context, customer_id: Any, closed: bool) -> e.Customer:
    """Only when nobody owes anybody: a debt must not go out of sight."""
    c = get(ctx, customer_id, lock=True)
    if closed and c.balance != 0:
        raise Refused("credit_not_settled")
    c.closed = bool(closed)
    return _saved(c)


def listed(ctx: Context, search: str, closed: bool, after: str | None, limit: int) -> list[e.Customer]:
    return store().customers.page(ctx.container.id, search=" ".join(search.split())[:120], closed=closed, after=after,
                                  limit=limit)


def receivables(ctx: Context, offset: int, limit: int) -> tuple[list[e.Customer], dict[str, Any]]:
    if offset < 0:
        raise Rejected("offset", "out_of_range")
    if not 1 <= limit <= 200:
        raise Rejected("limit", "out_of_range")
    s = store().customers
    return s.owing(ctx.container.id, offset, limit), s.totals(ctx.container.id)
