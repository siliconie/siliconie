"""Who is told about a record."""
from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from siliconie.kernel import ActorRef, Context, allowed

from siliconie.container.interface import api as containers

from ..domain import entities as e

MANAGE = "credentials.manage"


def told(ctx: Context, record: e.Record) -> list[UUID]:
    """The person, for their own. For a place's: whoever looks after it, or everybody who may when that person no
    longer does; and the member it is about. ``ctx`` is in the record's place."""
    if record.own:
        return [record.person_id] if record.person_id else []
    keepers = [record.keeper_id] if record.keeper_id and _may(ctx, record.keeper_id) else [
        p for p in containers.member_ids(record.container_id) if _may(ctx, p)]
    return list(dict.fromkeys([*keepers, *([record.person_id] if record.person_id else [])]))


def _may(ctx: Context, person: UUID) -> bool:
    # Whether they hold the permission, not whether they are signed in with a second factor at this moment.
    return allowed(replace(ctx, actor=ActorRef(person, "person", assurance=2)), MANAGE)
