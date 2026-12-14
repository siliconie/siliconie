"""A person's data in geo: the addresses they saved."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"addresses": [{"label": a.label, "address": a.address, "default": a.default}
                          for a in store().addresses.of(person)]}


def erase(ctx: Context, person: UUID) -> int:
    return store().addresses.remove_all(person)
