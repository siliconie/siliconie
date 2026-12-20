"""What may happen to a proposal, and what its reviews come to."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

FROM = {  # step -> the statuses it may be taken from
    "change": e.LIVE, "send": e.LIVE, "withdraw": e.LIVE, "review": (e.OPEN,), "accept": (e.OPEN,),
    "refuse": e.LIVE, "replace": (e.OPEN, e.RETURNED)}
AUTHORS = ("change", "send", "withdraw")  # steps only the author takes


def ready(p: e.Proposal, step: str, who: UUID | None) -> None:
    if step in AUTHORS and (who is None or p.author_id != who):
        raise Refused("proposals_not_yours")
    if p.status not in FROM[step]:
        raise Refused("proposals_finished" if not p.live else
                      "proposals_not_sent" if p.status == e.DRAFT else "proposals_returned")


def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    if not isinstance(value, str) or "\x00" in value:
        raise Rejected(field, "text_expected")
    value = value.strip()
    if required and not value:
        raise Rejected(field, "required")
    if len(value) > most:
        raise Rejected(field, "too_long")
    return value


def standing(p: e.Proposal, reviews: Iterable[e.Review], head: UUID | None) -> list[e.Review]:
    """What each reviewer last said, where it is still about the work as it is: not from before it was sent again
    or changed."""
    last: dict[UUID, e.Review] = {}
    for r in reviews:  # oldest first
        if r.person_id is not None:
            last[r.person_id] = r
    return [r for r in last.values() if r.head_id == head and (
        r.verdict == e.GOOD or p.sent_at is None or r.created_at is None or r.created_at >= p.sent_at)]


def credits(authors: Iterable[UUID], reviewers: Iterable[UUID], acceptor: UUID | None) -> list[tuple[UUID, str]]:
    """(person, role), each once. Somebody with several roles has each."""
    found = [*((x, e.AUTHOR) for x in authors), *((x, e.REVIEWER) for x in reviewers)]
    if acceptor is not None:
        found.append((acceptor, e.ACCEPTOR))
    return list(dict.fromkeys(found))
