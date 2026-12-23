"""What other packages may call. Everything else in authority is private to it.

Ownership (design D10): declare relations in your manifest with the kernel's ``Relation``, then

    from siliconie.authority.interface import api as authority
    authority.claim(ctx, "notes.note", note.id)          # when a note is created; the caller owns it
    authority.release(ctx, "notes.note", note.id)        # when it is deleted for good

Beyond owning, any relation you declare can be given to a person, to everyone holding a role in the record's
place, or to every member of a place; and a record can sit under a parent so relations come down from it:

    authority.grant(ctx, "notes.note", note.id, "reader", role="staff")
    authority.set_parent(ctx, "notes.note", note.id, "notes.notebook", book.id)
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from siliconie.kernel import Context

from ..application import access, assignments, entitlements, ownership, roles
from ..domain.entities import ENDED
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


def _subject(person: UUID | None, role: str | None, members: UUID | None) -> tuple[str, str]:
    given = [(k, v) for k, v in (("person", person), ("role", role), ("members", members)) if v is not None]
    if len(given) != 1:
        raise ValueError("name exactly one of person, role or members")
    return given[0][0], str(given[0][1])


def grant(ctx: Context, resource: str, resource_id: UUID | str, relation: str, *, person: UUID | None = None,
          role: str | None = None, members: UUID | None = None) -> None:
    """Give a relation to a record: to one person, to everyone holding a role in the record's place, or to every
    member of a place at or inside the record's."""
    ownership.grant(ctx, resource, str(resource_id), relation, *_subject(person, role, members))


def revoke(ctx: Context, resource: str, resource_id: UUID | str, relation: str, *, person: UUID | None = None,
           role: str | None = None, members: UUID | None = None) -> bool:
    return ownership.revoke(ctx, resource, str(resource_id), relation, *_subject(person, role, members))


def set_parent(ctx: Context, resource: str, resource_id: UUID | str, parent_resource: str = "",
               parent_id: UUID | str = "") -> None:
    """Put a record under another (in its own place or above), or take it out with no parent."""
    ownership.set_parent(ctx, resource, str(resource_id), parent_resource, str(parent_id))


def relations_on(ctx: Context, resource: str, resource_id: UUID | str) -> set[str]:
    """The relations the caller holds on a record here, counting roles, places and records above."""
    found = store().relationships.get(resource, str(resource_id))
    return access.relations_of(ctx, found) if found is not None else set()


def add_collaborator(ctx: Context, resource: str, resource_id: UUID | str, person: UUID) -> None:
    ownership.collaborate(ctx, resource, str(resource_id), person, add=True)


def remove_collaborator(ctx: Context, resource: str, resource_id: UUID | str, person: UUID) -> None:
    ownership.collaborate(ctx, resource, str(resource_id), person, add=False)


def owner_of(resource: str, resource_id: UUID | str) -> Owner | None:
    found = store().relationships.get(resource, str(resource_id))
    if found is None:
        return None
    people = tuple(UUID(x.subject_id) for x in store().links.of_record(found.id)
                   if x.relation == "collaborator" and x.subject_kind == "person")
    return Owner(found.owner_id, found.status, people, found.container_id)


def owned_ids(ctx: Context, permission: str) -> dict[str, list[str]]:
    """The ids of records, by resource, that the caller's relationships grant ``permission`` on here."""
    return access.related_ids(ctx, permission)


def roles_of(person_id: UUID, container_id: UUID) -> list[str]:
    """The codes of the roles a person holds in a container, counting those held above it within reach."""
    return list(access.access(person_id, ref(container_id), now()).inside.roles)


def licensed(container_id: UUID, package: str) -> bool:
    """Whether a place may use a package (or one operation of it): always where licences are not enforced, at the
    platform's root and for the core packages; otherwise when the place or one above it holds its key."""
    return entitlements.holds(ref(container_id), package) is not False


def give_role(ctx: Context, person_id: UUID, container_id: UUID, code: str, *, origin: str = "grant",
              reason: str = "") -> UUID:
    """Give a member a role in a container, as the caller: the same checks as granting it by hand, so nobody gives
    a role above their own. Given again, the same assignment stays. Its id, to end it with ``end_role``."""
    where = ref(container_id)
    return assignments.grant(ctx, person_id, where, roles.by_code(code, where), origin=origin, reason=reason).id


def end_role(ctx: Context, assignment_id: UUID, *, reason: str = "") -> bool:
    """Revoke an assignment ``give_role`` made. False when it had already ended."""
    found = store().assignments.get(assignment_id)
    if found is None or found.status in ENDED:
        return False
    assignments.change(ctx, found, "revoke", reason=reason)
    return True


def owners(container: UUID) -> list[UUID]:
    """The people who hold the owner role of a place."""
    from ..application.ports import store
    from ..domain.entities import OWNER_ROLE

    found: list[UUID] = []
    for role in store().roles.by_code(OWNER_ROLE, [container]):
        found += [a.person_id for a in store().assignments.of_role(role.id, container)]
    return sorted(set(found))
