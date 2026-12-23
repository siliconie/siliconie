"""Someone's own passes (``member``): to show at the door as a code or QR."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, page_of, query

from ..application.ports import refusals, store
from ..domain.errors import Refused
from . import shapes

MEMBER = ["member"]
OWN = "passes.own"
PERMISSIONS = [OWN]


@query("passes.mine.list", permission=OWN, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Your passes here, newest first, with their codes."""
    out = page_of(ctx, lambda after, limit: store().passes.page(ctx.container.id, after, limit,
                                                               person=ctx.actor.id), data, lambda p: p)
    return {**out, "items": shapes.passes(out["items"])}


@dataclass
class One:
    id: UUID


@query("passes.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    """One of your passes, with its code to show or turn into a QR."""
    with refusals():
        p = store().passes.get(data.id)
        if p is None or p.container_id != ctx.container.id or p.person_id != ctx.actor.id:
            raise Refused("no_such_pass")
        return shapes.one(p)


OPERATIONS = [mine_list, mine_show]
