"""Finance for other packages: post entries for their own records, such as a sale's revenue, in a place's book.
The package checks its own permissions first. Money through payments is booked by itself; give a payment's
``purpose`` an account with the setting ``finance.purpose_accounts``.

    from siliconie.finance.interface import api as finance

    sales = finance.account(ctx, "4000")
    finance.post(ctx, [{"account": cash["id"], "debit": "500"}, {"account": sales["id"], "credit": "500"}],
                 memo="Bread", source="shop", reference=str(order.id))
"""
from __future__ import annotations

from datetime import date
from typing import Any

from siliconie.kernel import Context

from ..application import books, entries
from . import shapes


def account(ctx: Context, code: str) -> dict[str, Any] | None:
    """The account with this code in the place's book, or None."""
    found = books.by_code(ctx, code)
    return None if found is None else shapes.account(found)


def post(ctx: Context, lines: list[dict[str, Any]], memo: str = "", on: date | None = None, *, source: str,
         reference: str = "") -> dict[str, Any]:
    """Post an entry for ``source`` (your package's name). With a ``reference``, an entry is posted once for it:
    posting again answers the first."""
    if reference:
        from ..application.ports import store

        found = store().entries.by_source(ctx.container.id, source, reference)
        if found is not None:
            return shapes.entry(found)
    return shapes.entry(entries.post(ctx, entries.lines_of(lines), memo, on, source=source, source_ref=reference))
