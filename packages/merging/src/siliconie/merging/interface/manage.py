"""Merging for a place's staff (``manage``). Repositories that their own package manages are not here."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, command, query

from siliconie.versions.interface import api as versions

from ..application import merging
from ..application.ports import refusals
from . import shapes

STAFF = ["manage"]
PREVIEW, MERGE = "merging.preview", "merging.merge"
PERMISSIONS = [PREVIEW, MERGE]


@dataclass
class Two:
    repository: UUID
    source: UUID  # the branch with the work
    target: UUID | None = None  # the branch that takes it in; none for the main one
    items: list[UUID] | None = None  # only the changes to these; none for all
    settled: list[Any] = field(default_factory=list)


def _plan(ctx: Context, data: Two) -> merging.Plan:
    repo = versions.general(ctx, data.repository)["id"]
    return merging.plan(ctx, repo, data.source, data.target, items=data.items, settled=data.settled)


@query("merging.preview", permission=PREVIEW, audiences=STAFF)
def preview(ctx: Context, data: Two) -> dict[str, Any]:
    """What merging would do, without doing it: the items it changes in the target, and the conflicts.

    A conflict is about one ``part`` of an item: ``title``, ``body``, ``fields.<key>``, ``place`` (under which item) or
    ``removed`` (one branch removed what the other changed or put something under). It is settled with
    ``{"item", "part", "take"}`` in ``settled``: ``target``, ``source``, ``old`` (as it was before both), ``both`` for
    a body (the target's lines, then the source's), or ``value`` with a ``value`` of your own for a title, a body or a
    field. Ask again with ``settled`` to see the outcome; ``open`` counts the ones left."""
    with refusals():
        return shapes.plan(_plan(ctx, data))


@dataclass
class TwoItem(Two):
    item: UUID = field(kw_only=True)


@query("merging.item.show", permission=PREVIEW, audiences=STAFF)
def item_show(ctx: Context, data: TwoItem) -> dict[str, Any]:
    """What one item would say once merged; null when it would be gone."""
    with refusals():
        return {"item": shapes.item(_plan(ctx, data), data.item)}


@dataclass
class Merge(Two):
    target_seen: UUID = field(kw_only=True)  # each branch's latest revision when the person looked
    source_seen: UUID = field(kw_only=True)
    message: str = ""


@command("merging.merge", permission=MERGE, audiences=STAFF)
def merge(ctx: Context, data: Merge) -> dict[str, Any]:
    """Merge, as one new revision on the target. Refused while a conflict is open, or when either branch moved on.
    Taking only some ``items`` leaves the rest for a later merge. A protected target takes a manager."""
    with refusals():
        repo = versions.general(ctx, data.repository)["id"]
        _, made = merging.merge(ctx, repo, data.source, data.target, source_seen=data.source_seen,
                                target_seen=data.target_seen, items=data.items, settled=data.settled,
                                message=data.message, manager=allowed(ctx, "versions.manage"))
        return {"revision": made}


OPERATIONS = [preview, item_show, merge]
