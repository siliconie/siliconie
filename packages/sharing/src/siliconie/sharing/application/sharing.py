"""Making, changing and taking back shares, for those who may share the thing, and for its place."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import ShareMade, ShareRevoked
from .ports import Subject, as_uuid, now, store, subject_of

Key = tuple[str, str]
MOST_DAYS, PUBLIC_URL = "sharing.most_days", "sharing.public_url"


class Thing:
    """A thing the person may share, with the plug-in that vouches for it. To anyone else there is no such thing."""

    def __init__(self, ctx: Any, type_: Any, thing_id: Any) -> None:
        kind, self.id = rules.subject_type(type_), rules.subject_id(thing_id)
        plugin = subject_of(kind)
        if plugin is None:
            raise Rejected("type", "sharing_type_unknown")
        place = plugin.place(ctx, self.id)
        if place is None or not (ctx.actor.system or plugin.can_share(ctx, self.id)):
            raise Refused("no_such_thing_to_share")
        self.type = kind
        self.place: UUID = place if isinstance(place, UUID) else UUID(str(place))
        self.plugin: Subject = plugin

    @property
    def key(self) -> Key:
        return self.type, self.id


def about(ctx: Any, keys: Iterable[Key]) -> dict[Key, dict[str, Any]]:
    """What the things are called."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for t, i in set(keys):
        by_type[t].append(i)
    out: dict[Key, dict[str, Any]] = {}
    for t, ids in by_type.items():
        plugin = subject_of(t)
        told = plugin.about(ctx, ids) if plugin is not None else {}
        out.update({(t, i): told.get(i) or {} for i in ids})
    return out


def _person(ctx: Context) -> UUID | None:
    return None if ctx.actor.system else ctx.actor.id


def _room(key: Key, at: datetime) -> None:
    """Shares of one thing are made one at a time, so that two people cannot both take the last place."""
    s = store().shares
    s.hold(key)
    if s.live(key, at) >= e.MAX_LIVE:
        raise Refused("sharing_too_many")


def create(ctx: Context, type_: Any, thing_id: Any, *, ends_at: datetime | None = None, note: Any = "",
           sign_in: bool = False, options: dict[str, Any] | None = None) -> tuple[e.Share, str]:
    """The share and its token, which is not to be had again."""
    thing, at = Thing(ctx, type_, thing_id), now()
    if thing.place != ctx.container.id:  # its place's own settings say how long, and its licence whether
        raise Refused("no_such_thing_to_share")
    ends = rules.ends(ends_at, at, int(ctx.settings(MOST_DAYS)))
    said = rules.note(note)
    kept = thing.plugin.clean(ctx, thing.id, dict(options or {}))
    _room(thing.key, at)
    token = rules.token()
    share = e.Share(id=new_id(), container_id=thing.place, subject_type=thing.type, subject_id=thing.id,
                    within=str(thing.plugin.within(ctx, thing.id) or "")[: e.MAX_ID], options=kept,
                    token_hash=rules.digest(token) or "", ends_at=ends, note=said, sign_in=bool(sign_in),
                    created_by=_person(ctx), created_at=at)
    store().shares.add(share)
    ctx.emit(ShareMade(share=share.id, container=share.container_id, subject_type=share.subject_type,
                       subject_id=share.subject_id, ends_at=share.ends_at, by=share.created_by))
    return share, token


def _get(ctx: Context, share_id: Any) -> e.Share:
    found = store().shares.get(as_uuid(share_id, "no_such_share"), lock=True)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_share")
    return found


def _may(ctx: Context, share: e.Share) -> bool:
    try:
        Thing(ctx, share.subject_type, share.subject_id)
    except (Refused, Rejected):
        return False
    return True


def change(ctx: Context, share_id: Any, given: dict[str, Any]) -> e.Share:
    """Its ``ends_at``, ``note`` or ``sign_in``. One that ended works again with a later end; one that was taken back
    does not."""
    share, at = _get(ctx, share_id), now()
    if not _may(ctx, share):
        raise Refused("no_such_share")
    if share.revoked_at is not None:
        raise Refused("sharing_revoked")
    if "ends_at" in given:
        if share.status(at) == e.ENDED:
            _room((share.subject_type, share.subject_id), at)
        share.ends_at = rules.ends(given["ends_at"], at, int(ctx.settings(MOST_DAYS)))
    if "note" in given:
        share.note = rules.note(given["note"])
    if "sign_in" in given:
        share.sign_in = bool(given["sign_in"])
    store().shares.save(share)
    return share


def revoke(ctx: Context, share_id: Any, *, place: bool = False) -> e.Share:
    """Take it back: its link stops working at once, for good. By those who may share the thing and by who made it;
    ``place`` says the caller looks after the whole place."""
    share = _get(ctx, share_id)
    if not (place or share.created_by == ctx.actor.id or _may(ctx, share)):
        raise Refused("no_such_share")
    if share.revoked_at is not None:
        return share
    share.revoked_by, share.revoked_at = _person(ctx), now()
    store().shares.save(share)
    ctx.emit(ShareRevoked(share=share.id, container=share.container_id, subject_type=share.subject_type,
                          subject_id=share.subject_id, made_by=share.created_by, by=share.revoked_by))
    return share


# -- lists ----------------------------------------------------------------------------------------------------------
def _status(value: str) -> str:
    if value and value not in e.STATUSES:
        raise Rejected("status", "sharing_bad_status")
    return value


def of(ctx: Context, type_: Any, thing_id: Any, status: str, after: str | None, limit: int) -> list[e.Share]:
    thing = Thing(ctx, type_, thing_id)
    return store().shares.of(thing.key, status=_status(status), now=now(), after=after, limit=limit)


def mine(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Share]:
    return store().shares.by(ctx.actor.id, ctx.container.id, status=_status(status), now=now(), after=after,
                             limit=limit)


def in_place(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Share]:
    return store().shares.within(ctx.container.id, status=_status(status), now=now(), after=after, limit=limit)


# -- for the packages that own things --------------------------------------------------------------------------------
def forget(type_: str, thing_id: str) -> int:
    return store().shares.forget((type_, str(thing_id)))


def forget_within(type_: str, within: str) -> int:
    return store().shares.forget_within(type_, str(within))
