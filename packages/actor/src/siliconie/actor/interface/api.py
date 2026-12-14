"""What other packages may use of actor, called in-process from inside their own operations. Everything here
runs in the caller's context and transaction, and answers with plain summaries, never actor's records.

    from siliconie.actor.interface import api as actors

    made = actors.create("person", "Asha", handle="asha")
    org = actors.represent("container", str(container.id), container.name)
    names = actors.actors([owner_id, *member_ids])
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import types
from siliconie.kernel.context import current

from ..application import actors as _actors
from ..application import organisations
from ..application.kinds import BASE, kinds as _kinds
from ..application.ports import store
from ..domain.entities import ACTIVE, Actor

MAX_BATCH = 500
PERSON, ORGANISATION, SERVICE = "person", "organisation", "service"


@dataclass(frozen=True)
class ActorSummary:
    """How to show an actor of any kind. ``avatar`` is a file id for a storage package to resolve. An
    organisation that stands for something says what: ``represents_kind`` (such as "container") and
    ``represents`` (its id)."""

    id: UUID
    kind: str
    display_name: str
    handle: str | None
    avatar: UUID | None
    active: bool
    represents: str | None = None
    represents_kind: str | None = None
    status: str = ACTIVE  # active, locked, closed or archived
    created_at: datetime | None = None


def _summaries(found: list[Actor]) -> dict[UUID, ActorSummary]:
    handles = store().handles.of_many([a.id for a in found])
    orgs = {o.id: o for o in store().organisations.many([a.id for a in found if a.kind == ORGANISATION])}
    out = {}
    for a in found:
        org = orgs.get(a.id)
        out[a.id] = ActorSummary(a.id, a.kind, a.display_name, handles.get(a.id), a.avatar_file_id, a.active,
                                 (org.represents or None) if org else None,
                                 (org.represents_kind or None) if org else None, a.status, a.created_at)
    return out


def actors(ids: Iterable[UUID]) -> dict[UUID, ActorSummary]:
    """Summaries of actors of any kind by id, for showing names next to records. Ids not found are left out. At
    most 500 at a time."""
    wanted = list(dict.fromkeys(ids))
    if len(wanted) > MAX_BATCH:
        raise ValueError(f"ask for at most {MAX_BATCH} actors at a time")
    return _summaries(store().actors.many(wanted))


def actor(actor_id: UUID) -> ActorSummary | None:
    return actors([actor_id]).get(actor_id)


def holder_of(handle: str) -> ActorSummary | None:
    found = _actors.holder_of(handle)
    return None if found is None else _summaries([found])[found.id]


def details(actor_id: UUID) -> dict[str, Any]:
    """The actor's kind's own part of how it is shown; empty for an unknown actor."""
    found = store().actors.get(actor_id)
    return {} if found is None else _actors.describe([found]).get(actor_id, {})


def can_sign_in(actor_id: UUID) -> bool:
    found = store().actors.get(actor_id)
    return found is not None and _actors.can_sign_in(found)


def kinds(base: str = BASE) -> list[str]:
    """The kinds of actor that can be made here, below ``base`` (every kind by default)."""
    return [k for k in _kinds() if types.is_a(k, base)]


def create(kind: str, display_name: str = "", *, actor_id: UUID | None = None, handle: str = "",
           avatar: UUID | None = None, status: str = ACTIVE, data: Mapping[str, Any] | None = None,
           created_at: datetime | None = None) -> ActorSummary:
    """Make an actor of a concrete kind. ``data`` is the kind's own part (an organisation's ``represents_kind``
    and ``represents``); ``actor_id`` keeps an id the actor already has."""
    made = _actors.create(current(), kind, display_name, actor_id=actor_id, handle=handle, avatar=avatar,
                          status=status, data=data, created_at=created_at)
    return _summaries([made])[made.id]


def update(actor_id: UUID, **changes: Any) -> ActorSummary:
    """Change an actor's ``display_name``, ``handle`` (empty: none) or ``avatar`` (None: none)."""
    found = _actors.update(current(), actor_id, **changes)
    return _summaries([found])[found.id]


def sync(actor_id: UUID, **fields: Any) -> ActorSummary:
    """For the package that keeps a kind: bring the base record's ``display_name``, ``avatar`` and ``status`` in
    step with its own record, under its own rules."""
    found = _actors.sync(current(), actor_id, **fields)
    return _summaries([found])[found.id]


def claim_handle(actor_id: UUID, handle: str) -> bool:
    """Give an actor a handle (empty: none). False when another actor holds it; Invalid when it is not one."""
    return _actors.claim_handle(actor_id, handle)


def release_handle(actor_id: UUID) -> None:
    _actors.release_handle(actor_id)


def handles(actor_ids: Iterable[UUID]) -> dict[UUID, str]:
    """The handles of those actors that have one."""
    return store().handles.of_many(list(actor_ids))


def matching(kind: str = BASE, *, status: str = "", text: str = "") -> Iterable[UUID]:
    """Ids of every actor of a kind (and the kinds below it) in a status, or whose name contains ``text`` or
    whose handle starts with it, whatever their status. For a kind's package to narrow its own lists: lazy, so
    ``Model.objects.filter(id__in=matching(...))`` runs as one query. Take ``list()`` of it to read it yourself."""
    return _actors.matching(kinds=kinds(kind), status=status, text=text)


def archive(actor_id: UUID, archived: bool = True) -> ActorSummary:
    found = _actors.archive(current(), actor_id, archived)
    return _summaries([found])[found.id]


def represent(kind: str, represents: str, display_name: str) -> ActorSummary:
    """The organisation that stands for a thing, such as a container, made the first time it is asked for."""
    found, _added = organisations.represent(current(), kind, represents, display_name)
    return _summaries([found])[found.id]


def represented(kind: str, represents: str) -> ActorSummary | None:
    found = organisations.represented(kind, str(represents))
    return None if found is None else _summaries([found])[found.id]


def handle_available(handle: str) -> bool:
    return _actors.available(handle)
