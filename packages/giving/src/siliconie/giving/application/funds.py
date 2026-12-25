"""The funds a place keeps."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import now, store


def fund(ctx: Context, key: Any) -> e.Fund:
    f = store().funds.get(key) if isinstance(key, UUID) else None
    if f is None and key:
        try:
            f = store().funds.get(UUID(str(key)))
        except ValueError:
            f = None
    if f is None or f.container_id != ctx.container.id:
        raise Refused("no_such_fund")
    return f


def set_fund(ctx: Context, key: UUID | None, given: dict[str, Any]) -> e.Fund:
    f = e.Fund(id=new_id(), container_id=ctx.container.id, name="", created_at=now()) if key is None else fund(ctx, key)
    if key is None or "name" in given:
        f.name = rules.text(given.get("name"), "name", 120, needed=True)
    if "code" in given:
        code = rules.text(given["code"], "code", 20).upper()
        other = store().funds.with_code(f.container_id, code) if code else None
        if other is not None and other.id != f.id:
            raise Rejected("code", "fund_code_taken")
        f.code = code
    if "category" in given:
        if given["category"] not in e.CATEGORIES:
            raise Rejected("category", "invalid_fund_category")
        f.category = given["category"]
    if "description" in given:
        f.description = rules.text(given["description"], "description", 2000)
    for name in ("online", "on_statements"):
        if name in given:
            setattr(f, name, bool(given[name]))
    if "sort_order" in given:
        f.sort_order = int(given["sort_order"] or 0)
    if "status" in given:
        if given["status"] not in (e.ACTIVE, e.ARCHIVED):
            raise Rejected("status", "invalid")
        f.status = given["status"]
    (store().funds.add if key is None else store().funds.save)(f)
    ctx.changed("giving.fund", resource=f.id)
    return f
