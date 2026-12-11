"""What the books say: every account's balance (a trial balance), what came in and went out over a time and
what the place holds (a summary), and one account's lines (a ledger)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import rules
from ..domain.entities import ASSET, EQUITY, EXPENSE, INCOME, LIABILITY
from . import books
from .ports import store

ZERO = Decimal("0")


def balances(ctx: Context, *, since: date | None = None, until: date | None = None) -> list[dict[str, Any]]:
    """Every account here with its debits, credits and balance, for entries dated from ``since`` to ``until``."""
    totals = store().entries.totals(ctx.container.id, since=since, until=until)
    out = []
    for a in books.accounts(ctx):
        debit, credit = totals.get(a.id, (ZERO, ZERO))
        out.append({"account": a, "debit": debit, "credit": credit, "balance": rules.balance(a, debit, credit)})
    return out


def trial_balance(ctx: Context, until: date | None = None) -> dict[str, Any]:
    rows = [r for r in balances(ctx, until=until) if r["debit"] or r["credit"]]
    debit = sum((r["debit"] for r in rows), ZERO)
    credit = sum((r["credit"] for r in rows), ZERO)
    return {"rows": rows, "debit": debit, "credit": credit, "balanced": debit == credit, "until": until,
            "currency": books.ensure(ctx).currency}


def summary(ctx: Context, since: date | None = None, until: date | None = None) -> dict[str, Any]:
    """Income less expenses from ``since`` to ``until``; and what the place holds and owes at ``until``."""
    flows = balances(ctx, since=since, until=until)
    held = balances(ctx, until=until)

    def total(rows, kind):
        return sum((r["balance"] for r in rows if r["account"].type == kind), ZERO)

    income, expenses = total(flows, INCOME), total(flows, EXPENSE)
    return {"since": since, "until": until, "currency": books.ensure(ctx).currency, "income": income,
            "expenses": expenses, "net": income - expenses, "assets": total(held, ASSET),
            "liabilities": total(held, LIABILITY), "equity": total(held, EQUITY),
            "earnings": total(held, INCOME) - total(held, EXPENSE)}


def ledger(ctx: Context, account_id: UUID, before: str | None, limit: int, since: date | None = None,
           until: date | None = None) -> list[SimpleNamespace]:
    """An account's lines, newest first, each with how it changed the account's balance."""
    a = books.account(ctx, account_id)
    rows = store().entries.ledger(a.id, int(before) if before else None, limit, since=since, until=until)
    return [SimpleNamespace(**row, change=rules.balance(a, row["debit"], row["credit"])) for row in rows]
