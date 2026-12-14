"""The base's use cases: making an actor of any kind, changing how it is shown, archiving, erasing, finding and
describing. Each calls the kind's hooks in the same transaction as its own change."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, NotFound
from siliconie.kernel.ids import new_id

from ..domain import rules
from ..domain.entities import ACTIVE, ARCHIVED, CLOSED, Actor
from .events import ActorArchived, ActorChanged, ActorErased, ActorRestored
from .kinds import hook
from .ports import now, refusals, store

_UNSET: Any = object()


# Finding ------------------------------------------------------------------------------------------------------

def find(actor_id: UUID) -> Actor:
    found = store().actors.get(actor_id)
    if found is None:
        raise NotFound(code="actor_not_found")
    return found


def holder_of(text: str) -> Actor | None:
    """Who holds a handle; None for a handle nobody holds or one that is not a valid handle."""
    try:
        handle = rules.check_handle(text)
    except ValueError:
        return None
    held = store().handles.owner(handle)
    return None if held is None else store().actors.get(held)


def search(text: str, limit: int = 20, kinds: list[str] | None = None) -> list[Actor]:
    """Active actors by handle (starting with the text) or name (containing it), handles first."""
    with refusals():
        text = rules.search_text(text)
    return store().actors.search(text, max(1, min(limit, rules.MAX_SEARCH)), kinds=kinds or None)


def describe(actors: Iterable[Actor]) -> dict[UUID, dict[str, Any]]:
    """Each kind's own part of how its actors are shown, asked once per kind."""
    by_kind: dict[str, list[UUID]] = {}
    for a in actors:
        by_kind.setdefault(a.kind, []).append(a.id)
    out: dict[UUID, dict[str, Any]] = {}
    for kind, ids in by_kind.items():
        out.update(hook(kind).describe(ids))
    return out


def can_sign_in(actor: Actor) -> bool:
    return bool(hook(actor.kind).can_sign_in())


# Changing -----------------------------------------------------------------------------------------------------

def create(ctx: Any, kind: str, display_name: str = "", *, actor_id: UUID | None = None, handle: str = "",
           avatar: UUID | None = None, status: str = ACTIVE, data: Mapping[str, Any] | None = None,
           created_at: datetime | None = None) -> Actor:
    """Make an actor of a concrete kind: the base record, its handle, then the kind's own part through its
    ``on_create`` hook, in one transaction. ``actor_id`` keeps an id the actor already has elsewhere."""
    kind_hook = hook(kind)
    with refusals():
        actor = Actor(id=actor_id or new_id(), kind=kind, created_at=created_at or now(),
                      display_name=rules.check_name(display_name), avatar_file_id=avatar,
                      status=rules.check_status(status))
        s = store()
        s.actors.add(actor)
        if handle:
            _claim(actor.id, handle)
        kind_hook.on_create(ctx, actor, dict(data or {}))
    ctx.changed("kind", "display_name", *(["handle"] if handle else []), resource=actor.id)
    ctx.emit(kind_hook.created(actor))
    return actor


def _claim(actor_id: UUID, text: str) -> str | None:
    s = store()
    if not (text or "").strip():
        s.handles.release(actor_id)
        return None
    handle = rules.check_handle(text)
    if not s.handles.claim(handle, actor_id, now()):
        raise Conflict(code="handle_taken")
    return handle


def claim_handle(actor_id: UUID, text: str) -> bool:
    """Give an actor a handle (an empty one takes it away). False when another actor holds it."""
    with refusals():
        try:
            _claim(actor_id, text)
        except Conflict:
            return False
    return True


def release_handle(actor_id: UUID) -> None:
    store().handles.release(actor_id)


def matching(*, kinds: list[str] | None = None, status: str = "", text: str = "") -> Iterable[UUID]:
    """Ids of actors of any status that match, for a kind's package to narrow its own lists by."""
    with refusals():
        if status:
            rules.check_status(status)
    text = (text or "").strip().removeprefix("@")
    return store().actors.ids(kinds=kinds, status=status, text=text)


def available(text: str) -> bool:
    with refusals():
        return store().handles.owner(rules.check_handle(text)) is None


def update(ctx: Any, actor_id: UUID, *, display_name: str | None = None, handle: str | None = None,
           avatar: UUID | None = _UNSET) -> Actor:
    """Change how an actor is shown. ``handle=""`` takes its handle away; ``avatar=None`` clears it."""
    s = store()
    actor = s.actors.locked(actor_id)
    if actor is None:
        raise NotFound(code="actor_not_found")
    fields: list[str] = []
    with refusals():
        if display_name is not None:
            actor.display_name = rules.check_name(display_name)
            fields.append("display_name")
        if handle is not None:
            _claim(actor.id, handle)
            fields.append("handle")
    if avatar is not _UNSET:
        actor.avatar_file_id = avatar
        fields.append("avatar")
    s.actors.save(actor)
    if fields:
        ctx.changed(*fields, resource=actor.id)
        ctx.emit(ActorChanged(actor=actor.id, kind=actor.kind, fields=tuple(fields)))
    return actor


def sync(ctx: Any, actor_id: UUID, *, display_name: str | None = None, avatar: UUID | None = _UNSET,
         status: str | None = None) -> Actor:
    """Bring the base record in step with a kind's package, which keeps its own rules for these fields (such
    as identity locking or closing a person). Says ``actor.changed`` for what differs; changes nothing else."""
    s = store()
    actor = s.actors.locked(actor_id)
    if actor is None:
        raise NotFound(code="actor_not_found")
    fields: list[str] = []
    with refusals():
        if display_name is not None and rules.check_name(display_name) != actor.display_name:
            actor.display_name = rules.check_name(display_name)
            fields.append("display_name")
        if status is not None and rules.check_status(status) != actor.status:
            actor.status = status
            fields.append("status")
    if avatar is not _UNSET and avatar != actor.avatar_file_id:
        actor.avatar_file_id = avatar
        fields.append("avatar")
    if fields:
        s.actors.save(actor)
        ctx.changed(*fields, resource=actor.id)
        ctx.emit(ActorChanged(actor=actor.id, kind=actor.kind, fields=tuple(fields)))
    return actor


def archive(ctx: Any, actor_id: UUID, archived: bool = True) -> Actor:
    """Archive an actor, or restore an archived one. A locked or closed actor stays as it is."""
    s = store()
    actor = s.actors.locked(actor_id)
    if actor is None:
        raise NotFound(code="actor_not_found")
    want = ARCHIVED if archived else ACTIVE
    if actor.status == want:
        return actor
    if actor.status not in (ACTIVE, ARCHIVED):
        raise Conflict(code="actor_not_active")
    actor.status = want
    s.actors.save(actor)
    hook(actor.kind).on_archive(ctx, actor.id, archived)
    ctx.changed("status", resource=actor.id)
    ctx.emit((ActorArchived if archived else ActorRestored)(actor=actor.id, kind=actor.kind))
    return actor


def erase(ctx: Any, actor_id: UUID) -> int:
    """Erase what is personal about an actor: the kind's part through ``on_erase``, then the base's name,
    picture and handle. The id and kind stay, closed, so records pointing at it still resolve."""
    s = store()
    actor = s.actors.locked(actor_id)
    if actor is None:
        return 0
    hook(actor.kind).on_erase(ctx, actor.id)
    s.handles.release(actor.id)
    actor.display_name, actor.avatar_file_id, actor.status = "", None, CLOSED
    s.actors.save(actor)
    ctx.emit(ActorErased(actor=actor.id, kind=actor.kind))
    return 1
