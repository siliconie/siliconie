"""What proposals holds about a person."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return store().people.export(person)


def forget(ctx: Context, person: UUID) -> int:
    """The work and what was said about it are the place's and stay; that this person did it goes."""
    return store().people.forget(person)
