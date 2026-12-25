"""Tenants (``member``): their leases, what they owe and the invoices to pay it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, query

from ..application.ports import store
from . import shapes

MEMBER = ["member"]
TENANT = "rentals.tenant"
PERMISSIONS = [TENANT]


@dataclass
class Nothing:
    pass


@query("rentals.mine", permission=TENANT, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """One's leases here, each with its charges; an unpaid one is paid with its invoice's token."""
    return {"items": [shapes.lease(x, full=True) for x in store().leases.of_tenant(ctx.actor.id)
                      if x.container_id == ctx.container.id]}


OPERATIONS = [mine]
