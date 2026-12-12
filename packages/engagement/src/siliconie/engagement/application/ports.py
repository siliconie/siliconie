"""Engagement's ports: its store, the plug-in a target's owner writes, and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Forbidden, Invalid, Mode, NotFound, contract, registry

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from ..domain.repositories import (Bookmarks, Counters, Follows, Forgetting, Mentions, Ratings, Reactions, Reports,
                                   Shares, StickerPacks, Stickers)


@contract
class Store(Contract):
    name = "engagement.store"
    mode = Mode.ONE

    reactions: Reactions
    ratings: Ratings
    bookmarks: Bookmarks
    follows: Follows
    shares: Shares
    mentions: Mentions
    reports: Reports
    counters: Counters
    packs: StickerPacks
    stickers: Stickers
    forgetting: Forgetting


@contract
class TargetType(Contract):
    """A kind of thing people engage with, plugged in by the package that owns it, such as ``thread.message``.
    Engagement refuses a type nobody plugged in, and anything ``can_see`` does not allow: a target nobody vouches
    for is never shown.

    ``ctx`` is the asking person's; the target may be in any place. Answer from the target's own records, and keep
    each call cheap: a page of targets asks about each of them."""

    name = "engagement.target"
    mode = Mode.ALL
    type: str = ""

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        """The place the target belongs to, or None when there is no such target."""
        raise NotImplementedError

    def can_see(self, ctx: Any, target_id: str) -> bool:
        """May the person in ``ctx`` see the target (and so engage with it)?"""
        raise NotImplementedError

    def visible(self, ctx: Any, target_ids: list[str]) -> set[str]:
        """Which of these targets the person may see. Override when one query answers for all of them."""
        return {t for t in target_ids if self.can_see(ctx, t)}

    def rules(self, ctx: Any, target_id: str) -> e.Rules:
        """What may be done with the target. The default allows everything but ratings."""
        return e.Rules()

    def can_moderate(self, ctx: Any, target_id: str) -> bool:
        """May the person in ``ctx`` decide reports on the target, such as its author or the place's managers?
        Platform moderators always may."""
        return False

    def about(self, ctx: Any, target_id: str) -> dict[str, Any]:
        """For notifications and lists: ``{"title": …, "link": …, "owner": <person id or None>}``. The owner is told
        when people react to, rate or share the target."""
        return {}


MODERATE = "engagement.moderate"


def store() -> Store:
    return registry.one("engagement.store")


def owner_of(target_type: str) -> TargetType:
    for impl in registry.active("engagement.target"):
        if impl.type == target_type:
            return impl
    raise NotFound(code="target_type_unknown")


def target_types() -> list[str]:
    return sorted({impl.type for impl in registry.active("engagement.target")})


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None


class Seen:
    """A target the person may see, with its owner's plug-in, place and rules."""

    def __init__(self, ctx: Any, target_type: Any, target_id: Any) -> None:
        with refusals():
            kind, tid = rules.target_type(target_type), rules.target_id(target_id)
        self.owner = owner_of(kind)
        self.target = e.Target(kind, tid)
        place = self.owner.place(ctx, tid)
        if place is None or not self.owner.can_see(ctx, tid):
            raise NotFound(code="target_not_found")
        self.place: UUID = place if isinstance(place, UUID) else UUID(str(place))
        self._ctx = ctx
        self._rules: e.Rules | None = None

    @property
    def rules(self) -> e.Rules:
        if self._rules is None:
            self._rules = rules.check_rules(self.owner.rules(self._ctx, self.target.id))
        return self._rules

    def about(self) -> dict[str, Any]:
        try:
            return dict(self.owner.about(self._ctx, self.target.id) or {})
        except Exception:  # what a notification says must not undo what was done
            return {}


def is_moderator(ctx: Any) -> bool:
    """A platform moderator: may decide any report."""
    from siliconie.kernel import allowed

    return allowed(ctx, MODERATE)


def require_moderator(ctx: Any, seen: Seen) -> None:
    if not (is_moderator(ctx) or seen.owner.can_moderate(ctx, seen.target.id)):
        raise Forbidden(code="not_a_moderator")
