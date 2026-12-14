"""Organisations that stand for something, such as a container acting as itself: made the first time they are
asked for, and found by what they stand for."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Conflict

from ..domain import rules
from ..domain.entities import Actor
from ..domain.errors import Rejected
from . import actors
from .ports import refusals, store

ORGANISATION = "organisation"


def represented(kind: str, represents: str) -> Actor | None:
    found = store().organisations.find(kind, str(represents))
    return None if found is None else store().actors.get(found.id)


def represent(ctx: Any, kind: str, represents: str, display_name: str) -> tuple[Actor, bool]:
    """The organisation that stands for ``(kind, represents)``, made the first time it is asked for. When two
    requests make it at once, both answer the same one."""
    with refusals():
        kind, represents = rules.check_represents(kind, str(represents))
        if not kind:
            raise Rejected("represents_kind", "required")
        rules.check_name(display_name, required=True)
    found = represented(kind, represents)
    if found is not None:
        return found, False
    try:
        with store().savepoint():
            made = actors.create(ctx, ORGANISATION, display_name,
                                 data={"represents_kind": kind, "represents": represents})
    except Conflict as exc:  # made by another request a moment ago
        found = represented(kind, represents) if exc.code == "already_represented" else None
        if found is None:
            raise
        return found, False
    return made, True
