"""What a student, or a guardian with an account, sees (``member``)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, query

from ..application import students
from . import shapes

MEMBER = ["member"]
OWN = "enrolment.mine"
PERMISSIONS = [OWN]


@dataclass
class Nothing:
    pass


@query("enrolment.mine", permission=OWN, audiences=MEMBER)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """Oneself as a student here, and the students one is a guardian of, with their classes."""
    return {"items": [{**shapes.row(s), "as": role} for s, role in students.mine(ctx.actor.id, ctx.container.id)]}


@dataclass
class One:
    id: UUID


@query("enrolment.mine.show", permission=OWN, audiences=MEMBER)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    for s, role in students.mine(ctx.actor.id, ctx.container.id):
        if s.id == data.id:
            return {**shapes.full(s, staff=False), "as": role}
    raise NotFound(code="no_such_student")


OPERATIONS = [mine, mine_show]
