"""What links holds about a person: the links they made or decided."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return store().people.export(person)


def forget(ctx: Context, person: UUID) -> int:
    """The links stay, as they belong to the things they join; who made or decided them goes."""
    return store().people.forget(person)
