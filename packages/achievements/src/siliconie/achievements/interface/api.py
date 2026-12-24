"""What other packages use to reward people: XP for something done (once per key), and badges by code."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import earning

__all__ = ["award", "grant", "progress"]


def award(ctx: Context, person: UUID, xp: int, reason: str, key: str) -> dict[str, Any]:
    """Give ``xp`` for ``reason`` (say "lesson.done"); the same ``key`` never counts twice."""
    return earning.award(ctx, person, xp, reason, key)


def grant(ctx: Context, person: UUID, code: str, note: str = "") -> None:
    earning.grant(ctx, person, code, note)


def progress(place: UUID, person: UUID) -> dict[str, Any]:
    return earning.shown(earning.progress(place, person))
