"""Operations for members (the ``member`` audience): what they may do here, and what they own."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from siliconie.kernel import Context, Invalid, query

from ..application import access
from ..application.ports import store
from . import shapes

MEMBER = ["member"]
READ = "authority.access.read"
PERMISSIONS = [READ]


@query("authority.access.mine", permission=READ, audiences=MEMBER)
def mine(ctx: Context) -> dict[str, Any]:
    """Every permission you hold in this container, and the roles that give them."""
    return access.permissions_here(ctx.actor.id, ctx.container, ctx.now)


@dataclass
class Check:
    permissions: list[str] = field(default_factory=list)


@query("authority.access.check", permission=READ, audiences=MEMBER)
def check(ctx: Context, data: Check) -> dict[str, bool]:
    """Whether you hold each of these permissions here: for showing or hiding parts of an app."""
    if len(data.permissions) > 200:
        raise Invalid(fields={"permissions": "too_many"})
    out = {}
    for p in data.permissions:
        decision = access.decide(ctx, p)
        out[p] = bool(decision and decision.allowed)
    return out


@query("authority.ownership.mine", permission=READ, audiences=MEMBER)
def owned(ctx: Context) -> dict[str, Any]:
    """The records you own or work on in this container."""
    return {"items": [shapes.relationship(r) for r in store().relationships.involving(ctx.actor.id, ctx.container.id)]}


OPERATIONS = [mine, check, owned]
