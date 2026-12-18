"""Likes, saves, ratings, follows and shares from engagement, where it is installed."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from siliconie.kernel import Context, on

from ..application import collecting
from ..domain import entities as e


def _record(kind: str, event: Any, value: Decimal | None = None) -> None:
    collecting.record(kind, event.target_type, event.target_id, person=event.person, container=event.container,
                      value=value)


@on("engagement.reaction.added")
def reacted(ctx: Context, event: Any) -> None:
    _record(e.LIKE, event)


@on("engagement.bookmark.added")
def saved(ctx: Context, event: Any) -> None:
    _record(e.SAVE, event)


@on("engagement.rating.set")
def rated(ctx: Context, event: Any) -> None:
    _record(e.RATE, event, Decimal(event.value))


@on("engagement.follow.added")
def followed(ctx: Context, event: Any) -> None:
    _record(e.FOLLOW, event)


@on("engagement.shared")
def shared(ctx: Context, event: Any) -> None:
    _record(e.SHARE, event)


LISTENERS = [reacted, saved, rated, followed, shared]
