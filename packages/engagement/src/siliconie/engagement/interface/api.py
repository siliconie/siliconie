"""Engagement for other packages, such as the one that owns a target. ``ctx`` is the person's.

    from siliconie.engagement.interface import api as engagement

    engagement.mention(ctx, "thread.message", message_id, people)  # as sent or edited
    engagement.state(ctx, "thread.message", ids)                   # counts and what the person did, for a page
    engagement.followers("thread.thread", thread_id)               # to tell them something new
    engagement.forget("thread.message", message_id)                # once it is deleted for good
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import reading, stickers, targets


def mention(ctx: Context, target_type: str, target_id: Any, people: Iterable[UUID]) -> list[UUID]:
    """Set who is mentioned in a target; only people newly mentioned are told. Your package decides who may be
    mentioned. Answers who is mentioned now."""
    return targets.mention(ctx, target_type, str(target_id), people)


def state(ctx: Context, target_type: str, target_ids: list[Any], parts: list[str] | None = None) -> dict[str, Any]:
    """Like ``engagement.state``: counts, what the person did, ratings and what they may do, by target id."""
    return reading.state(ctx, target_type, [str(t) for t in target_ids], list(parts or reading.PARTS))


def followers(target_type: str, target_id: Any, limit: int = 10000) -> list[UUID]:
    return targets.followers(target_type, str(target_id), limit)


def forget(target_type: str, target_id: Any) -> int:
    """Remove everything about a target that is gone. Answers how many records went."""
    return targets.forget(target_type, target_id)


def sticker_usable(ctx: Context, sticker_id: Any, place: UUID) -> bool:
    """May this sticker be used in this place (to send it in a message, say)?"""
    return stickers.usable(ctx, str(sticker_id), place)


def sticker_links(sticker_ids: list[UUID]) -> dict[UUID, str]:
    """Short-lived links to stickers' pictures, by sticker id; a sticker that is gone is left out."""
    return stickers.links(stickers.find(sticker_ids))


def following(person: UUID, target_type: str, limit: int = 500) -> list[str]:
    """The targets of a type a person follows, such as the shops they follow."""
    from ..application.ports import store

    return [f.target_id for f in store().follows.all_by(person) if f.target_type == target_type][:limit]


def bookmarked(person: UUID, target_type: str, limit: int = 200) -> list[str]:
    """The targets of a type a person saved, newest first."""
    from ..application.ports import store

    return [b.target_id for b in store().bookmarks.by_person(person, None, limit, target_type=target_type)]
