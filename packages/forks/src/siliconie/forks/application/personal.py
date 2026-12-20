"""What forks holds about a person."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return store().people.export(person)


def forget(ctx: Context, person: UUID) -> int:
    """Copies are their place's and stay; that this person made them goes."""
    return store().people.forget(person)
