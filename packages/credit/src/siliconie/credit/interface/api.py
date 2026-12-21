"""What other packages may use of credit, in-process, in the caller's context (in the customer's place) and transaction.

    from siliconie.credit.interface import api as credit

    credit.charge(ctx, customer_id, "12000", source="pos", reference=str(sale.id), note="Receipt 104")
    credit.cancel(ctx, source="pos", reference=str(sale.id), reason="Sale voided")

A charge is written in the books here, against sales or the income account you name: do not book that part of the sale
again. Refusals come as the kernel's errors, such as ``credit_over_limit``."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.finance.interface import api as finance
from siliconie.kernel import Context

from ..application import customers, ledger
from ..application.ports import refusals
from ..domain.errors import Rejected
from . import shapes


def charge(ctx: Context, customer: UUID, amount: Any, *, source: str, reference: str, note: str = "",
           account: str = "") -> dict[str, Any]:
    """The customer owes ``amount`` more for your own sale. ``source`` is your package and ``reference`` your sale's
    id: asking again answers the first charge, so a retry never charges twice."""
    with refusals():
        if not source or len(source) > 60:
            raise Rejected("source", "required")
        return shapes.movement(ledger.charge(ctx, customer, amount, note, source=source, reference=reference,
                                             account=account))


def cancel(ctx: Context, *, source: str, reference: str, reason: str) -> dict[str, Any] | None:
    """Your sale was called off: undo its charge, in the books too. Asking again answers the first undoing. None when
    it was never charged."""
    with refusals():
        found = ledger.cancel(ctx, source, reference, reason)
    return None if found is None else shapes.movement(found)


def customer(ctx: Context, customer_id: UUID) -> dict[str, Any]:
    """A customer of the place, with ``balance`` and ``available``."""
    with refusals():
        return shapes.customer(customers.get(ctx, customer_id), finance.currency(ctx))
