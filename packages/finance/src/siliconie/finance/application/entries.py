"""Journal entries: post one, reverse one, read them. Entries are numbered one after another in each place's
book and never change; a reversing entry undoes one."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, NotFound, new_id

from ..domain import rules
from ..domain.entities import MANUAL, Entry, Line
from . import books
from .ports import now, refusals, store


def lines_of(raw: list[dict[str, Any]]) -> list[Line]:
    """Lines as a client sends them: ``{"account", "debit"}`` or ``{"account", "credit"}``, and a memo."""
    out = []
    with refusals():
        for item in raw or []:
            try:
                account_id = UUID(str(item.get("account")))
            except ValueError:
                raise rules.Rejected("lines", "unknown_account") from None
            out.append(Line(account_id=account_id, debit=rules.amount(item.get("debit"), "lines", zero=True),
                            credit=rules.amount(item.get("credit"), "lines", zero=True),
                            memo=rules.clean_memo(item.get("memo") or "", "lines")))
    return out


def post(ctx: Context, lines: list[Line], memo: str = "", on: date | None = None, *, source: str = MANUAL,
         source_ref: str = "", reverses: UUID | None = None) -> Entry:
    book = books.ensure(ctx, lock=True)
    s = store()
    accounts = {a.id: a for a in s.accounts.of_place(ctx.container.id)}
    with refusals():
        rules.check_lines(lines)
        rules.check_accounts(lines, accounts)
        memo = rules.clean_memo(memo)
    e = Entry(id=new_id(), container_id=ctx.container.id, number=book.next_number, date=on or ctx.now.date(),
              memo=memo, lines=lines, source=source, source_ref=source_ref, reverses=reverses,
              created_by=ctx.actor.id if ctx.actor.kind == "person" else None, created_at=now())
    s.entries.add(e)
    book.next_number += 1
    s.books.save(book)
    return e


def get(ctx: Context, entry_id: UUID) -> Entry:
    e = store().entries.get(entry_id)
    if e is None or e.container_id != ctx.container.id:
        raise NotFound(code="entry_not_found")
    return e


def reverse(ctx: Context, entry_id: UUID, memo: str = "", on: date | None = None) -> Entry:
    """Undo an entry with one that swaps its debits and credits."""
    original = get(ctx, entry_id)
    if original.reversed_by is not None or original.reverses is not None:
        raise Conflict(code="entry_already_reversed")
    undo = post(ctx, rules.reversed_lines(original.lines), memo or f"Reverses entry {original.number}", on,
                source=original.source, source_ref=f"reverses:{original.id}", reverses=original.id)
    store().entries.mark_reversed(original.id, undo.id)
    return undo


def page(ctx: Context, before: str | None, limit: int, **only: Any) -> list[Entry]:
    books.ensure(ctx)
    return store().entries.page(ctx.container.id, before, limit, **only)
