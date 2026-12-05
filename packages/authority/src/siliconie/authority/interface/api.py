"""What other packages may call. Everything else in authority is private to it.

Ownership (design D10): declare relations in your manifest with the kernel's ``Relation``, then

    from siliconie.authority.interface import api as authority
    authority.claim(ctx, "notes.note", note.id)          # when a note is created; the caller owns it
    authority.release(ctx, "notes.note", note.id)        # when it is deleted for good
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from siliconie.kernel import Context

from ..application import access, ownership
from ..application.ports import ref, store, now


@dataclass(frozen=True)
class Owner:
    owner: UUID | None
    status: str  # owned, container or orphaned
    collaborators: tuple[UUID, ...]
    container: UUID


def claim(ctx: Context, resource: str, resource_id: UUID | str, owner: UUID | None = None) -> None:
    ownership.claim(ctx, resource, str(resource_id), owner)


def release(ctx: Context, resource: str, resource_id: UUID | str) -> None:
    ownership.release(ctx, resource, str(resource_id))


def transfer(ctx: Context, resource: str, resource_id: UUID | str, to: UUID) -> None:
    ownership.transfer(ctx, resource, str(resource_id), to)


def add_collaborator(ctx: Context, resource: str, resource_id: UUID | str, person: UUID) -> None:
    ownership.collaborate(ctx, resource, str(resource_id), person, add=True)


def remove_collaborator(ctx: Context, resource: str, resource_id: UUID | str, person: UUID) -> None:
    ownership.collaborate(ctx, resource, str(resource_id), person, add=False)


def owner_of(resource: str, resource_id: UUID | str) -> Owner | None:
    found = store().relationships.get(resource, str(resource_id))
    if found is None:
        return None
    return Owner(found.owner_id, found.status, tuple(found.collaborators), found.container_id)


def owned_ids(ctx: Context, permission: str) -> dict[str, list[str]]:
    """The ids of records, by resource, that the caller's relationships grant ``permission`` on here."""
    return access.related_ids(ctx, permission)


def roles_of(person_id: UUID, container_id: UUID) -> list[str]:
    """The codes of the roles a person holds in a container, counting those held above it within reach."""
    return list(access.access(person_id, ref(container_id), now()).inside.roles)
