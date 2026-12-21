"""What somebody holding a link may do: open it, read on, and fetch a file. The link works while its share is live, its
place is open and licensed, and the thing is still there."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Unauthenticated, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.packages import enabled

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import Subject, now, store, subject_of

OPEN = "sharing.open"


@dataclass
class Opened:
    share: e.Share
    subject: Subject
    there: Any  # the system's context in the thing's place


def _offered(there: Any) -> bool:
    """Is the place open, and may it still use sharing?"""
    return there.container.active and enabled("sharing", there.container) and all(
        judge.entitled(there, OPEN) is not False for judge in registry.active("kernel.entitlements"))


@contextmanager
def held(ctx: Context, token: Any) -> Iterator[Opened]:
    """The share a token is for. An unknown one, and one whose place or thing is gone, are all the same answer; only
    somebody who holds a real link learns that it ended."""
    digest = rules.digest(token)
    share = store().shares.by_hash(digest) if digest else None
    subject = subject_of(share.subject_type) if share is not None else None
    if share is None or subject is None or registry.one("kernel.container_directory").resolve(
            share.container_id) is None:
        raise Refused("no_such_share_link")
    status = share.status(now())
    if status != e.LIVE:
        raise Refused("sharing_ended" if status == e.ENDED else "sharing_revoked")
    if share.sign_in and not ctx.actor.is_a("person"):
        raise Unauthenticated(code="sign_in_to_open")
    with system_context(share.container_id) as there:
        if not _offered(there):
            raise Refused("no_such_share_link")
        yield Opened(share, subject, there)


def show(ctx: Context, token: Any) -> dict[str, Any]:
    with held(ctx, token) as x:
        seen = x.subject.view(x.there, x.share.subject_id, x.share.options)
        if seen is None:
            raise Refused("no_such_share_link")
        store().shares.opened(x.share.id, now())
        return {"type": x.share.subject_type, "ends_at": x.share.ends_at, "view": seen}


def parts(ctx: Context, token: Any, wanted: list[str]) -> list[dict[str, Any]]:
    if len(wanted) > e.MAX_PARTS:
        raise Rejected("parts", "too_many")
    with held(ctx, token) as x:
        return x.subject.parts(x.there, x.share.subject_id, x.share.options, wanted) if wanted else []


def file(ctx: Context, token: Any, part: str, file_id: str) -> dict[str, Any]:
    with held(ctx, token) as x:
        return x.subject.file(x.there, x.share.subject_id, x.share.options, part, file_id)
