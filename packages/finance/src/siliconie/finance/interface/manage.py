"""A place's books (the ``manage`` audience): its accounts, its journal, money in, out and back, and reports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import books, entries, money, reports
from . import shapes

MANAGE = ["manage"]
READ = "finance.read"
POST = "finance.post"
ACCOUNTS = "finance.accounts"
COLLECT = "finance.collect"
PAY_OUT = "finance.pay_out"
REFUND = "finance.refund"
PERMISSIONS = [READ, POST, ACCOUNTS, COLLECT, PAY_OUT, REFUND]


def _names(ctx: Context) -> dict[Any, Any]:
    return {a.id: a for a in books.accounts(ctx)}


# The book and its accounts -----------------------------------------------------------------------------------

@query("finance.book.show", permission=READ, audiences=MANAGE)
def book(ctx: Context) -> dict[str, Any]:
    """This place's book: its currency and how many entries it has. Opened with the standard chart on first
    use."""
    b = books.ensure(ctx)
    return {"currency": b.currency, "entries": b.next_number - 1, "created_at": b.created_at}


@query("finance.account.list", permission=READ, audiences=MANAGE)
def accounts(ctx: Context) -> dict[str, Any]:
    """Every account here, by code, with its balance."""
    return {"items": [shapes.account(r["account"], r["balance"]) for r in reports.balances(ctx)]}


@dataclass
class NewAccount:
    code: str  # such as "4200"
    name: str
    type: str  # asset, liability, equity, income or expense
    description: str = ""


@command("finance.account.create", permission=ACCOUNTS, audiences=MANAGE)
def create_account(ctx: Context, data: NewAccount) -> dict[str, Any]:
    """Add an account to this place's chart."""
    return shapes.account(books.create(ctx, data.code, data.name, data.type, data.description))


@dataclass
class AccountChange:
    id: UUID
    code: str | None = None
    name: str | None = None
    description: str | None = None
    active: bool | None = None  # false: no new entries may use it


@command("finance.account.update", permission=ACCOUNTS, audiences=MANAGE)
def update_account(ctx: Context, data: AccountChange) -> dict[str, Any]:
    """Rename an account, change its code or description, or stop or resume using it."""
    return shapes.account(books.update(ctx, data.id, {"code": data.code, "name": data.name,
                                                      "description": data.description, "active": data.active}))


# The journal ---------------------------------------------------------------------------------------------------

@dataclass
class Entries(Page):
    account: UUID | None = None
    source: str | None = None  # manual or payments


@query("finance.entry.list", permission=READ, audiences=MANAGE)
def entry_list(ctx: Context, data: Entries) -> dict[str, Any]:
    """The journal, newest first."""
    names = _names(ctx)
    return page_of(ctx, lambda before, limit: entries.page(ctx, before, limit, account_id=data.account,
                                                            source=data.source),
                   data, lambda e: shapes.entry(e, names))


@dataclass
class One:
    id: UUID


@query("finance.entry.show", permission=READ, audiences=MANAGE)
def entry_show(ctx: Context, data: One) -> dict[str, Any]:
    return shapes.entry(entries.get(ctx, data.id), _names(ctx))


@dataclass
class NewEntry:
    lines: list[dict[str, Any]] = field(default_factory=list)  # [{"account", "debit"|"credit", "memo"}]
    memo: str = ""
    on: date | None = None  # the day it is dated; empty: today


@command("finance.entry.post", permission=POST, audiences=MANAGE)
def post(ctx: Context, data: NewEntry) -> dict[str, Any]:
    """Post a journal entry: two lines or more, its debits equal to its credits."""
    return shapes.entry(entries.post(ctx, entries.lines_of(data.lines), data.memo, data.on), _names(ctx))


@dataclass
class Reverse:
    id: UUID
    memo: str = ""
    on: date | None = None  # the day it is dated; empty: today


@command("finance.entry.reverse", permission=POST, audiences=MANAGE)
def reverse(ctx: Context, data: Reverse) -> dict[str, Any]:
    """Undo an entry with one that swaps its debits and credits."""
    return shapes.entry(entries.reverse(ctx, data.id, data.memo, data.on), _names(ctx))


# Money in, out and back -------------------------------------------------------------------------------------------

@dataclass
class MoneyIn:
    amount: str
    into: UUID  # the account it landed in: cash, bank…
    source: UUID  # what it is for: sales, other income…
    memo: str = ""
    on: date | None = None  # the day it is dated; empty: today


@command("finance.money.record_in", permission=POST, audiences=MANAGE)
def record_in(ctx: Context, data: MoneyIn) -> dict[str, Any]:
    """Record money that came in outside payments, such as cash at the counter."""
    return shapes.entry(money.record_in(ctx, data.amount, data.into, data.source, data.memo, data.on),
                        _names(ctx))


@dataclass
class MoneyOut:
    amount: str
    out_of: UUID  # the account it left: cash, bank…
    to: UUID  # what it was for: an expense, a debt paid…
    memo: str = ""
    on: date | None = None  # the day it is dated; empty: today


@command("finance.money.record_out", permission=POST, audiences=MANAGE)
def record_out(ctx: Context, data: MoneyOut) -> dict[str, Any]:
    """Record money that went out outside payments, such as cash paid for supplies."""
    return shapes.entry(money.record_out(ctx, data.amount, data.out_of, data.to, data.memo, data.on),
                        _names(ctx))


def _asked(out: dict[str, Any]) -> dict[str, Any]:
    return {"request": shapes.request(out["request"]), "payment": out["payment"]}


@dataclass
class Collect:
    amount: str
    phone: str
    account: UUID  # what it is for: sales, other income…
    network: str = ""
    memo: str = ""


@command("finance.money.collect", permission=COLLECT, audiences=MANAGE)
def collect(ctx: Context, data: Collect) -> dict[str, Any]:
    """Ask someone to pay through payments; it is booked to ``account`` once they do."""
    return _asked(money.collect(ctx, data.amount, data.phone, data.account, network=data.network, memo=data.memo))


@dataclass
class PayOut:
    amount: str
    phone: str
    account: UUID  # what it is for: an expense, a debt paid…
    name: str = ""
    network: str = ""
    memo: str = ""


@command("finance.money.pay_out", permission=PAY_OUT, audiences=MANAGE)
def pay_out(ctx: Context, data: PayOut) -> dict[str, Any]:
    """Send money to someone through payments; it is booked to ``account`` once it is sent."""
    return _asked(money.pay_out(ctx, data.amount, data.phone, data.account, network=data.network,
                                name=data.name, memo=data.memo))


@dataclass
class GiveBack:
    payment: UUID
    amount: str = ""  # empty: all that is left
    account: UUID | None = None  # empty: refunds given
    memo: str = ""


@command("finance.money.refund", permission=REFUND, audiences=MANAGE)
def refund(ctx: Context, data: GiveBack) -> dict[str, Any]:
    """Give back part or all of a payment this place received; it is booked once it is sent."""
    return _asked(money.refund(ctx, data.payment, data.amount or None, data.account, data.memo))


@query("finance.money.list", permission=READ, audiences=MANAGE)
def requests(ctx: Context, data: Page) -> dict[str, Any]:
    """Money asked for, sent and given back through payments, newest first, and whether it is booked."""
    return page_of(ctx, lambda before, limit: money.page(ctx, before, limit), data, shapes.request)


# Reports -----------------------------------------------------------------------------------------------------------

@dataclass
class Until:
    until: date | None = None


@query("finance.report.trial_balance", permission=READ, audiences=MANAGE)
def trial_balance(ctx: Context, data: Until) -> dict[str, Any]:
    """Every account's debits, credits and balance up to a day; the debits and credits always agree."""
    out = reports.trial_balance(ctx, data.until)
    return {**out, "rows": [shapes.balance_row(r) for r in out["rows"]], "debit": shapes.money(out["debit"]),
            "credit": shapes.money(out["credit"])}


@dataclass
class Between:
    since: date | None = None
    until: date | None = None


@query("finance.report.summary", permission=READ, audiences=MANAGE)
def summary(ctx: Context, data: Between) -> dict[str, Any]:
    """Income, expenses and what is left over a time; what the place holds, owes and has earned at its end."""
    out = reports.summary(ctx, data.since, data.until)
    return {k: (shapes.money(v) if k not in ("since", "until", "currency") else v) for k, v in out.items()}


@dataclass
class Ledger(Page):
    account: UUID | None = None
    since: date | None = None
    until: date | None = None


@query("finance.report.ledger", permission=READ, audiences=MANAGE)
def ledger(ctx: Context, data: Ledger) -> dict[str, Any]:
    """One account's lines, newest first, each with how it changed the balance."""
    from siliconie.kernel import Invalid

    if data.account is None:
        raise Invalid(fields={"account": "required"})
    return page_of(ctx, lambda before, limit: reports.ledger(ctx, data.account, before, limit, data.since,
                                                              data.until), data, shapes.ledger_line)


OPERATIONS = [book, accounts, create_account, update_account, entry_list, entry_show, post, reverse, record_in,
              record_out, collect, pay_out, refund, requests, trial_balance, summary, ledger]
