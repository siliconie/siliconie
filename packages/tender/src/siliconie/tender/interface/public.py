"""Public tenders, for anyone, signed in or not. Limited per address."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, page_of, query

from ..application import bidding
from ..application.ports import now, refusals, store
from . import shapes

LOOK = "tender.look"  # only these operations use it, so anyone may
LOOK_LIMIT = (Limit(60, 60, per="address"),)


@dataclass
class Find(Page):
    category: str = ""  # works, goods, services or consulting
    text: str = ""  # in the title or the reference
    place: UUID | None = None  # one buyer's


@query("tender.public.list", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def public_list(ctx: Context, data: Find) -> dict[str, Any]:
    """Tenders anyone can bid on now, from every buyer, the newest first."""
    return shapes.page(page_of(ctx, lambda after, limit: store().tenders.open_to_all(
        now(), data.category, data.text.strip()[:100], data.place, after, limit), data, shapes.brief))


@dataclass
class One:
    id: UUID


@query("tender.public.show", permission=LOOK, anonymous=True, limits=LOOK_LIMIT)
def public_show(ctx: Context, data: One) -> dict[str, Any]:
    """A public tender: what is asked, its documents, addenda and answers, and the result if the buyer shows it."""
    with refusals():
        return shapes.outside(ctx, bidding.public(data.id))


OPERATIONS = [public_list, public_show]
