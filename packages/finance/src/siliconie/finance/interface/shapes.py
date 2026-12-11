"""How finance's records are shown in answers. Amounts are decimals written as text, such as "2000.00"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain.entities import Account, Entry, Request

CENT = Decimal("0.01")


def money(value: Any) -> str:
    return str(Decimal(value).quantize(CENT))


def account(a: Account, balance: Any = None) -> dict[str, Any]:
    out = {"id": a.id, "code": a.code, "name": a.name, "type": a.type, "role": a.role, "active": a.active,
           "description": a.description}
    if balance is not None:
        out["balance"] = money(balance)
    return out


def entry(e: Entry, names: dict[Any, Account] | None = None) -> dict[str, Any]:
    names = names or {}
    return {"id": e.id, "number": e.number, "date": e.date, "memo": e.memo, "source": e.source,
            "source_ref": e.source_ref, "reverses": e.reverses, "reversed_by": e.reversed_by,
            "total": money(e.total), "created_by": e.created_by, "created_at": e.created_at,
            "lines": [{"account": x.account_id,
                       "account_name": names[x.account_id].name if x.account_id in names else "",
                       "account_code": names[x.account_id].code if x.account_id in names else "",
                       "debit": money(x.debit), "credit": money(x.credit), "memo": x.memo} for x in e.lines]}


def request(r: Request) -> dict[str, Any]:
    return {"id": r.id, "kind": r.kind, "account": r.account_id, "payment": r.payment_id, "memo": r.memo,
            "status": r.status, "entry": r.entry_id, "created_by": r.created_by, "created_at": r.created_at}


def balance_row(row: dict[str, Any]) -> dict[str, Any]:
    return {**account(row["account"]), "debit": money(row["debit"]), "credit": money(row["credit"]),
            "balance": money(row["balance"])}


def ledger_line(row: Any) -> dict[str, Any]:
    return {"id": row.id, "entry": row.entry, "number": row.number, "date": row.date, "memo": row.memo,
            "debit": money(row.debit), "credit": money(row.credit), "change": money(row.change)}
