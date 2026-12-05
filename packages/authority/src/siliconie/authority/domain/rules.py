"""Authority's rules, free of storage and of the framework."""
from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from .entities import (CONTAINER_WIDE, EVERYTHING, HELD, NONE, ORPHANED, OWNED, OWNER, SUBJECTS, WILDCARDS, Assignment,
                       Relationship, Role)
from .errors import Blocked, Rejected

_CODE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_KEY = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
MAX_LABEL = 120
MAX_PERMISSIONS = 500
MAX_KEYS = 500
MAX_LINKS = 200  # relations given on one record
MAX_DEPTH = 10  # records above records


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


def check_link(declared: Iterable[str], relation: str, kind: str, given: int) -> None:
    """Whether a relation can be given on a record that already has ``given`` links."""
    if relation == OWNER:
        raise Rejected("relation", "owner_by_transfer")
    if relation not in declared:
        raise Rejected("relation", "relation_not_declared")
    if kind not in SUBJECTS:
        raise Rejected("kind", "invalid")
    if given >= MAX_LINKS:
        raise Rejected("relation", "too_many")


def check_parent(r: Relationship, chain: list[Relationship]) -> None:
    """``chain`` is the would-be parent and the records above it, nearest first."""
    if any(p.id == r.id for p in chain):
        raise Rejected("parent", "parent_cycle")
    if len(chain) >= MAX_DEPTH:
        raise Rejected("parent", "too_deep")


def inherited(declared: dict[str, frozenset[str]], from_parent, held_above: set[str]) -> set[str]:
    """The relations on a record that come down from what is held on its parent. ``from_parent(name)`` gives the
    parent relations that bring ``name``."""
    return {name for name in declared if from_parent(name) & held_above}


def departed(r: Relationship, person: UUID, policy: str, now: datetime) -> bool:
    """A person left the record's container. True when the record changed."""
    changed = False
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

