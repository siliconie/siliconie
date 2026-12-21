"""Sharing for other packages. One whose things can be shared plugs in a ``Subject`` (``interface.subjects``), and
calls ``forget`` when one of its things goes, or ``forget_within`` when a larger thing goes with all its parts."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from siliconie.kernel import Context

from ..application import sharing
from ..application.ports import now, refusals
from ..domain import rules
from . import shapes


def create(ctx: Context, type_: str, thing_id: Any, *, ends_at: datetime | None = None, note: str = "",
           sign_in: bool = False, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """``{"share", "token", "url"}``, as the person in ``ctx`` or as the system, in the thing's place. Hand the token
    on; it cannot be had again."""
    with refusals():
        made, token = sharing.create(ctx, type_, thing_id, ends_at=ends_at, note=note, sign_in=sign_in,
                                     options=options)
        return {"share": shapes.share(made, now(), sharing.about(ctx, [(made.subject_type, made.subject_id)])),
                "token": token, "url": rules.address(str(ctx.settings(sharing.PUBLIC_URL) or ""), token)}


def revoke(ctx: Context, share_id: Any) -> None:
    with refusals():
        sharing.revoke(ctx, share_id)


def forget(ctx: Context, type_: str, thing_id: Any) -> int:
    """The thing is gone: so are its shares. Answers how many."""
    return sharing.forget(type_, str(thing_id))


def forget_within(ctx: Context, type_: str, within: Any) -> int:
    """A larger thing is gone with its parts: the shares of every thing of ``type_`` that was part of it go."""
    return sharing.forget_within(type_, str(within))
