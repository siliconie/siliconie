"""A place's book and its chart of accounts. A place's book is opened the first time finance is used there, with
the standard chart (``entities.CHART``), in the currency of the setting ``finance.currency``."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id

from ..domain import rules
from ..domain.entities import CHART, Account, Book
from .ports import now, refusals, store

CURRENCY = "finance.currency"


def ensure(ctx: Context, *, lock: bool = False) -> Book:
    """This place's book, opened with the standard chart if it has none yet."""
    s, place = store(), ctx.container.id
    book = s.books.locked(place) if lock else s.books.get(place)
    if book is not None:
        return book
    with refusals():
        currency = rules.clean_currency(str(ctx.settings(CURRENCY) or "TZS"))
    s.books.add(Book(container_id=place, currency=currency, created_at=now()))
    for code, name, kind, role in CHART:
        if s.accounts.by_code(place, code) is None:
            s.accounts.add(Account(id=new_id(), container_id=place, code=code, name=name, type=kind, role=role,
                                   created_at=now()))
    return s.books.locked(place) if lock else s.books.get(place)


def accounts(ctx: Context) -> list[Account]:
    ensure(ctx)
    return store().accounts.of_place(ctx.container.id)


def account(ctx: Context, account_id: UUID) -> Account:
    found = store().accounts.get(account_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="account_not_found")
    return found


def by_role(ctx: Context, role: str) -> Account:
    ensure(ctx)
    found = store().accounts.by_role(ctx.container.id, role)
    if found is None:
        raise NotFound(code="account_not_found")
    return found


def by_code(ctx: Context, code: str) -> Account | None:
    ensure(ctx)
    return store().accounts.by_code(ctx.container.id, code)


def create(ctx: Context, code: str, name: str, kind: str, description: str = "") -> Account:
    ensure(ctx)
    with refusals():
        a = Account(id=new_id(), container_id=ctx.container.id, code=rules.clean_code(code),
                    name=rules.clean_name(name), type=rules.clean_type(kind),
                    description=rules.clean_memo(description, "description"), created_at=now())
    if store().accounts.by_code(a.container_id, a.code) is not None:
        raise Conflict(code="account_code_taken")
    store().accounts.add(a)
    return a


def update(ctx: Context, account_id: UUID, changes: dict[str, Any]) -> Account:
    """Rename an account, give it a new code or description, or stop or resume using it. Its type stays: its
    entries were booked by it."""
    a = account(ctx, account_id)
    with refusals():
        if changes.get("code") is not None:
            code = rules.clean_code(changes["code"])
            other = store().accounts.by_code(a.container_id, code)
            if other is not None and other.id != a.id:
                raise Conflict(code="account_code_taken")
            a.code = code
        if changes.get("name") is not None:
            a.name = rules.clean_name(changes["name"])
        if changes.get("description") is not None:
            a.description = rules.clean_memo(changes["description"], "description")
    if changes.get("active") is not None:
        if not changes["active"] and a.role:
            raise Conflict(code="account_in_use")  # finance books payments to it
        a.active = bool(changes["active"])
    store().accounts.save(a)
    return a
