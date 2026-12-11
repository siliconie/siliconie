"""What other packages may use of identity, called in-process from inside their own operations. Everything here
runs in the caller's context and transaction, and answers with plain summaries, never identity's records.

    from siliconie.identity.interface import api as identity

    actor = identity.represent("container", str(container.id), container.name)
    names = identity.actors([owner_id, *member_ids])
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel.context import current

from ..application import profiles
from ..application.ports import store
from ..domain.entities import ACTIVE, EMAIL, PERSON, PHONE, REPRESENTED, Person, RepresentedActor

MAX_BATCH = 500


@dataclass(frozen=True)
class ActorSummary:
    """How to show an actor: a person (``kind="person"``) or a represented actor (``kind`` is what it stands for,
    such as "container"). ``avatar`` is a file id for a documents package to resolve."""

    id: UUID
    kind: str
    display_name: str
    handle: str | None
    avatar: UUID | None
    active: bool
    represents: str | None = None


def _person(p: Person, handle: str | None) -> ActorSummary:
    return ActorSummary(p.id, PERSON, p.display_name, handle, p.avatar_file_id, p.active)


def _represented(a: RepresentedActor, handle: str | None) -> ActorSummary:
    return ActorSummary(a.id, a.kind, a.display_name, handle, a.avatar_file_id, a.status == ACTIVE, a.represents)


def actors(ids: Iterable[UUID]) -> dict[UUID, ActorSummary]:
    """Summaries of people and represented actors by id, for showing names next to records. Ids not found are
    left out. At most 500 at a time."""
    wanted = list(dict.fromkeys(ids))
    if len(wanted) > MAX_BATCH:
        raise ValueError(f"ask for at most {MAX_BATCH} actors at a time")
    s = store()
    people = s.people.many(wanted)
    handles = s.handles.of_many(PERSON, [p.id for p in people])
    out = {p.id: _person(p, handles.get(p.id)) for p in people}
    rest = [i for i in wanted if i not in out]
    if rest:
        found = s.actors.many(rest)
        handles = s.handles.of_many(REPRESENTED, [a.id for a in found])
        out.update({a.id: _represented(a, handles.get(a.id)) for a in found})
    return out


def actor(actor_id: UUID) -> ActorSummary | None:
    return actors([actor_id]).get(actor_id)


def holder_of(handle: str) -> ActorSummary | None:
    held = profiles.owner_of(handle)
    return actor(held[1]) if held else None


def represent(kind: str, represents: str, display_name: str) -> ActorSummary:
    """The actor that stands for a thing, such as a container, made the first time it is asked for."""
    found, _added = profiles.represent(current(), kind, represents, display_name)
    return _represented(found, profiles.handle_of(REPRESENTED, found.id))


def represented(kind: str, represents: str) -> ActorSummary | None:
    found = store().actors.find(kind, str(represents))
    return None if found is None else _represented(found, profiles.handle_of(REPRESENTED, found.id))


def update_represented(actor_id: UUID, **changes: Any) -> ActorSummary:
    """Change a represented actor's ``display_name``, ``handle``, ``avatar`` or ``archived``."""
    found = profiles.update_represented(current(), actor_id, **changes)
    return _represented(found, profiles.handle_of(REPRESENTED, found.id))


def verified_emails(person_id: UUID) -> list[str]:
    """The email addresses a person has proved they hold, for matching an invitation sent to one. Never show
    them to anyone but the person."""
    return [i.value for i in store().identifiers.of(person_id, kind=EMAIL, verified=True)]


def verified_phones(person_id: UUID) -> list[str]:
    """The phone numbers a person has proved they hold, for sending them a message. Never show them to anyone
    but the person."""
    return [i.value for i in store().identifiers.of(person_id, kind=PHONE, verified=True)]


def service_account(account_id: UUID) -> dict[str, Any] | None:
    """A service account: its ``id``, the ``container`` it belongs to, its ``name``, and whether it is
    ``active`` (not disabled). None if there is none."""
    found = store().service_accounts.get(account_id)
    if found is None:
        return None
    return {"id": found.id, "container": found.container_id, "name": found.name,
            "active": found.disabled_at is None}
