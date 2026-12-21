"""What sharing holds about a person: the shares they made or took back. Who opened a share is not kept."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return store().people.export(person)


def forget(ctx: Context, person: UUID) -> int:
    """The shares stay, as the place decides about its things; who made or took them back goes."""
    return store().people.forget(person)
