"""A person's data in payroll: their payslips, and where their pay goes."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"payslips": [{"run": str(p.run_id), "place": str(p.container_id), "currency": p.currency,
                          "gross": str(p.gross), "net": str(p.net), "lines": p.lines}
                         for p in store().payslips.everywhere(person)],
            "pay_to": [{"place": str(x.container_id), "method": x.method, "account": x.account,
                        "network": x.network, "name": x.name} for x in store().pay_to.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Where their pay goes is removed; payslips stay, as a place must keep its pay records for the tax
    authority."""
    return store().pay_to.remove_all(person)
