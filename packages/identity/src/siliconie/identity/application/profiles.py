"""How people and represented actors are named and shown: handles, avatars, and the actors that stand for
things such as containers."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.ids import new_id

from ..domain import rules
from ..domain.entities import ACTIVE, ARCHIVED, PERSON, REPRESENTED, RepresentedActor
from .events import ActorRepresented, ProfileChanged
from .ports import as_invalid, now, store


# Handles ------------------------------------------------------------------------------------------------------

def parse_handle(text: str) -> str:
    with as_invalid():
        return rules.check_handle(text)


def handle_of(owner_kind: str, owner_id: UUID) -> str | None:
    return store().handles.of(owner_kind, owner_id)


def owner_of(text: str) -> tuple[str, UUID] | None:
    """Who holds a handle; None for a handle nobody holds or one that is not a valid handle."""
    try:
        handle = rules.check_handle(text)
    except ValueError:
        return None
    return store().handles.owner(handle)


def available(text: str) -> bool:
    return store().handles.owner(parse_handle(text)) is None


def set_handle(owner_kind: str, owner_id: UUID, text: str) -> str | None:
    """Give an owner a handle, or take it away with an empty one. Conflict when someone else holds it."""
    s = store()
    if not (text or "").strip():
        s.handles.release(owner_kind, owner_id)
        return None
    handle = parse_handle(text)
    if not s.handles.claim(handle, owner_kind, owner_id, now()):
        raise Conflict(code="handle_taken")
    return handle


def changed(ctx: Any, owner_kind: str, owner_id: UUID, fields: list[str]) -> None:
    if fields:
        ctx.changed(*fields, resource=owner_id)
        ctx.emit(ProfileChanged(owner_kind=owner_kind, owner=owner_id, fields=tuple(fields)))


# Represented actors -------------------------------------------------------------------------------------------

def represent(ctx: Any, kind: str, represents: str, display_name: str) -> tuple[RepresentedActor, bool]:
    """The actor that stands for ``(kind, represents)``, made the first time it is asked for."""
    with as_invalid():
        kind = rules.check_kind(kind)
        display_name = rules.check_name(display_name, "display_name")
    if not 1 <= len(str(represents)) <= 64:
        raise Invalid(fields={"represents": "invalid"})
    actor, added = store().actors.add_once(RepresentedActor(
        id=new_id(), kind=kind, represents=str(represents), display_name=display_name, created_at=now()))
    if added:
        ctx.emit(ActorRepresented(actor=actor.id, kind=actor.kind, represents=actor.represents))
    return actor, added


def represented(actor_id: UUID) -> RepresentedActor:
    found = store().actors.get(actor_id)
    if found is None:
        raise NotFound()
    return found


_UNSET: Any = object()


def update_represented(ctx: Any, actor_id: UUID, *, display_name: str | None = None, handle: str | None = None,
                       avatar: UUID | None = _UNSET, archived: bool | None = None) -> RepresentedActor:
    """Change how a represented actor is shown. ``handle=""`` takes its handle away; ``avatar=None`` clears it."""
    actor, fields = represented(actor_id), []
    if display_name is not None:
        with as_invalid():
            actor.display_name = rules.check_name(display_name, "display_name")
        fields.append("display_name")
    if avatar is not _UNSET:
        actor.avatar_file_id = avatar
        fields.append("avatar")
    if archived is not None:
        actor.status = ARCHIVED if archived else ACTIVE
        fields.append("status")
    if handle is not None:
        set_handle(REPRESENTED, actor.id, handle)
        fields.append("handle")
    store().actors.save(actor)
    changed(ctx, REPRESENTED, actor.id, fields)
    return actor


def person_avatar(ctx: Any, person: Any, file_id: UUID | None) -> None:
    person.avatar_file_id = file_id
    store().people.save(person)
    changed(ctx, PERSON, person.id, ["avatar"])
