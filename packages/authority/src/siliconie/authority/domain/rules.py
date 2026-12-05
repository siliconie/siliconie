"""Authority's rules, free of storage and of the framework."""
from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from .entities import (CONTAINER_WIDE, EVERYTHING, HELD, NONE, ORPHANED, OWNED, WILDCARDS, Assignment, Relationship,
                       Role)
from .errors import Blocked, Rejected

_CODE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_KEY = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
MAX_LABEL = 120
MAX_PERMISSIONS = 500
MAX_KEYS = 500
MAX_COLLABORATORS = 100


def check_code(code: str) -> str:
    if not isinstance(code, str) or not _CODE.match(code):
        raise Rejected("code", "invalid")
    return code


def check_label(label: str) -> str:
    label = (label or "").strip()
    if not label or len(label) > MAX_LABEL:
        raise Rejected("label", "invalid")
    return label


def check_wildcard(value: str) -> str:
    if value not in WILDCARDS:
        raise Rejected("wildcard", "invalid")
    return value


def check_permissions(permissions: Iterable[str], known: set[str]) -> list[str]:
    wanted = sorted(set(permissions))
    if len(wanted) > MAX_PERMISSIONS:
        raise Rejected("permissions", "too_many")
    if any(p not in known for p in wanted):
        raise Rejected("permissions", "unknown_permission")
    return wanted


def check_keys(keys: Iterable[str]) -> list[str]:
    wanted = sorted(set(keys))
    if len(wanted) > MAX_KEYS or not all(isinstance(k, str) and _KEY.match(k) for k in wanted):
        raise Rejected("keys", "invalid")
    return wanted


def check_window(start: datetime | None, until: datetime | None, now: datetime,
                 max_duration: timedelta | None) -> None:
    if until is not None and until <= (start or now):
        raise Rejected("effective_until", "before_start")
    if max_duration is not None and (until is None or until - (start or now) > max_duration):
        raise Rejected("effective_until", "too_long")


def covers(role: Role, permission: str, *, root_only: bool) -> bool:
    """Whether a role grants a permission. ``root_only`` says the permission is only ever used at the root."""
    if role.retired:
        return False
    if role.wildcard == EVERYTHING or (role.wildcard == CONTAINER_WIDE and not root_only):
        return True
    return permission in role.grants()


def within(role: Role, held: set[str], held_wildcard: str, root_only: set[str]) -> bool:
    """Escalation: whether someone holding ``held`` (and ``held_wildcard``) may hand out this role."""
    if held_wildcard == EVERYTHING:
        return True
    if role.wildcard == EVERYTHING:
        return False
    if role.wildcard == CONTAINER_WIDE:
        return held_wildcard == CONTAINER_WIDE
    for p in role.grants():
        if p in held:
            continue
        if held_wildcard == CONTAINER_WIDE and p not in root_only:
            continue
        return False
    return True


def entitled(keys: Iterable[str], operation: str) -> bool:
    """An operation is entitled when its name, or any dotted prefix of it, is a key."""
    keys = set(keys)
    parts = operation.split(".")
    return any(".".join(parts[:i]) in keys for i in range(1, len(parts) + 1))


# Ownership --------------------------------------------------------------------------------------------------------

def transfer(r: Relationship, to: UUID) -> None:
    if r.owner_id == to and r.status == OWNED:
        raise Blocked("already_owner")
    r.previous_owner_id, r.owner_id, r.status, r.orphaned_at = r.owner_id, to, OWNED, None
    if to in r.collaborators:
        r.collaborators.remove(to)


def add_collaborator(r: Relationship, person: UUID) -> None:
    if person == r.owner_id and r.status == OWNED:
        raise Blocked("already_owner")
    if person in r.collaborators:
        return
    if len(r.collaborators) >= MAX_COLLABORATORS:
        raise Rejected("collaborator", "too_many")
    r.collaborators.append(person)


def remove_collaborator(r: Relationship, person: UUID) -> None:
    if person in r.collaborators:
        r.collaborators.remove(person)


def departed(r: Relationship, person: UUID, policy: str, now: datetime) -> bool:
    """A person left the record's container. True when the record changed."""
    changed = False
    if person in r.collaborators:
        r.collaborators.remove(person)
        changed = True
    if r.owner_id == person and r.status == OWNED and policy != "keep":
        r.previous_owner_id, r.owner_id = person, None
        r.status = ORPHANED if policy == ORPHANED else HELD
        r.orphaned_at = now if policy == ORPHANED else None
        changed = True
    return changed


def is_last_owner(owner_assignments: list[Assignment], person: UUID, now: datetime) -> bool:
    """Whether ``person`` holds the only effective owner assignment among these."""
    holders = {a.person_id for a in owner_assignments if a.is_effective(now)}
    return holders == {person}

