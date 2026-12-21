"""How pos's records are shown in answers. Amounts are decimals written as text, such as "2000.00"."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from ..domain import entities as e

CENT = Decimal("0.01")


def money(value: Any) -> str | None:
    return None if value is None else str(Decimal(value).quantize(CENT))


def sale(s: e.Sale) -> dict[str, Any]:
    return {"id": s.id, "number": s.number, "reference": s.reference, "method": s.method, "status": s.status,
            "lines": s.lines, "total": money(s.total), "currency": s.currency, "tendered": money(s.tendered),
            "change": money(s.change), "customer": s.customer_id, "payment": s.payment_id, "refund": s.refund_id,
            "entry": s.entry_id, "note": s.note, "failure": s.failure, "void_reason": s.void_reason,
            "sold_at": s.sold_at, "cashier": s.created_by, "created_at": s.created_at, "voided_by": s.voided_by,
            "voided_at": s.voided_at, "updated_at": s.updated_at}


def _counts(row: dict[str, Any]) -> dict[str, Any]:
    return {"count": row["count"], "total": money(row["total"]), "voided": row["voided"],
            "voided_total": money(row["voided_total"])}


def summary(found: dict[str, Any], names: dict[UUID, str]) -> dict[str, Any]:
    return {"start": found["start"], "end": found["end"], "time_zone": found["time_zone"],
            "totals": _counts(found["totals"]),
            "days": [{"day": r["day"], **_counts(r)} for r in found["days"]],
            "methods": [{"method": r["method"], **_counts(r)} for r in found["methods"]],
            "cashiers": [{"cashier": r["cashier"], "name": names.get(r["cashier"], ""), **_counts(r)}
                         for r in found["cashiers"]]}
