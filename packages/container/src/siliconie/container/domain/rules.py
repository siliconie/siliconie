"""Container's rules, without I/O. Callers pass in what the rules need to know."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from datetime import datetime

from .entities import (ACTIVE, ACTOR, EMAIL, LEFT, PENDING, PROTECTED, PUBLIC, REMOVED, SUSPENDED,
                       VISIBILITIES, Invitation, Kind)
from .errors import Blocked, Rejected

CODE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
NAME_LENGTH = 200
DESCRIPTION_LENGTH = 5000
ROLE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


# Names and addresses -------------------------------------------------------------------------------------------

def check_code(value: str, field: str = "code") -> str:
    if not isinstance(value, str) or not CODE.match(value):
        raise Rejected(field, "code_format")
    return value


def check_slug(value: str, field: str = "slug") -> str:
    if not isinstance(value, str) or not SLUG.match(value):
        raise Rejected(field, "slug_format")
    return value


def slugify(name: str) -> str:
    """An address segment from a name: lower case letters, digits and hyphens."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:63].strip("-")
    return slug or "container"


def check_name(value: str, field: str = "name", *, required: bool = True) -> str:
    cleaned = (value or "").strip()
    if required and not cleaned:
        raise Rejected(field, "required")
    if len(cleaned) > NAME_LENGTH:
        raise Rejected(field, "too_long")
    return cleaned


def check_description(value: str) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) > DESCRIPTION_LENGTH:
        raise Rejected("description", "too_long")
    return cleaned


def check_visibility(value: str) -> str:
    if value not in VISIBILITIES:
        raise Rejected("visibility", "unknown_visibility")
    return value


def check_roles(values: Iterable[str]) -> list[str]:
    roles = list(dict.fromkeys(values))
    if len(roles) > 20 or not all(isinstance(r, str) and ROLE.match(r) for r in roles):
        raise Rejected("roles", "role_format")
    return roles


def parse_address(address: str) -> list[str]:
    """``acme/sales`` -> ``["acme", "sales"]``."""
    parts = [p for p in (address or "").strip().strip("/").split("/") if p]
    if not parts or len(parts) > 32:
        raise Rejected("address", "invalid")
    for p in parts:
        check_slug(p, "address")
    return parts


# Visibility ----------------------------------------------------------------------------------------------------
# Visibility decides discovery and joining together. public: listed, anyone may join. protected: listed, joining
# needs an approved request or an invitation. private: not listed, invitation only.

def discoverable(visibility: str) -> bool:
    return visibility in (PUBLIC, PROTECTED)


def joins_directly(visibility: str) -> bool:
    return visibility == PUBLIC


def takes_requests(visibility: str) -> bool:
    return visibility == PROTECTED


# Kinds ---------------------------------------------------------------------------------------------------------

def lineage(code: str, kinds: Mapping[str, Kind]) -> tuple[str, ...]:
    """The kind and the broader kinds above it, the kind itself first."""
    out: list[str] = []
    current: str | None = code
    while current is not None and current not in out:
        out.append(current)
        k = kinds.get(current)
        current = k.parent if k else None
    return tuple(out)


def defaults(code: str, kinds: Mapping[str, Kind]) -> dict:
    """The settings a new container of this kind starts with: its broader kinds' defaults, then its own, so the
    narrower kind wins."""
    merged: dict = {}
    for c in reversed(lineage(code, kinds)):
        k = kinds.get(c)
        if k is not None:
            merged.update(k.defaults)
    return merged


def check_kind_parent(code: str, parent: str | None, kinds: Mapping[str, Kind]) -> None:
    """A kind's broader kind must exist and must not lie below it."""
    if parent is None:
        return
    if parent not in kinds:
        raise Rejected("parent", "unknown_kind")
    if code in lineage(parent, kinds):
        raise Rejected("parent", "loop")


def check_kind(kind: Kind | None) -> Kind:
    """A kind containers may be made of: known, active and not abstract."""
    if kind is None or not kind.active:
        raise Rejected("kind", "unknown")
    if kind.abstract:
        raise Rejected("kind", "abstract")
    return kind


def check_placement(kind: Kind | None, kinds: Mapping[str, Kind], parent_kind: str | None, *,
                    standalone: bool = False) -> Kind:
    """Whether a container of ``kind`` may be made under a container of ``parent_kind`` (None: as a root).
    ``standalone`` is for the top of a template that may be built on its own, whatever its kind."""
    check_kind(kind)
    if parent_kind is None:
        if not (kind.can_be_root or standalone):
            raise Blocked("not_a_root_kind", "This kind of container cannot stand on its own.")
        return kind
    if kind.parents and not set(kind.parents) & set(lineage(parent_kind, kinds)):
        raise Blocked("kind_not_allowed_here", "This kind of container cannot go there.")
    return kind


def check_child(*, depth: int, max_depth: int, children: int, max_children: int, lineage_codes: tuple[str, ...],
                allowed: list[str]) -> None:
    """The parent's limits on a new child. A limit of 0 means none. ``allowed`` empty means any kind; a broad
    kind in it admits every kind below it."""
    if max_depth and depth > max_depth:
        raise Blocked("too_deep", "Containers cannot go that deep here.")
    if max_children and children >= max_children:
        raise Blocked("too_many_children", "This container has as many containers inside as it may.")
    if allowed and not set(allowed) & set(lineage_codes):
        raise Blocked("kind_not_allowed_here", "This kind of container is not allowed here.")


def check_move(path: tuple, new_parent_path: tuple, *, height: int, max_depth: int, outside: int = 0) -> None:
    """Moving the container at ``path`` (whose subtree is ``height`` levels tall, 1 for a leaf) under the
    container at ``new_parent_path``. ``outside``: the levels above the place that set ``max_depth``, not counted."""
    if new_parent_path[: len(path)] == path:
        raise Blocked("move_into_itself", "A container cannot be moved inside itself.")
    if max_depth and len(new_parent_path) - outside + height > max_depth:
        raise Blocked("too_deep", "Containers cannot go that deep there.")


# Membership ----------------------------------------------------------------------------------------------------

def check_join(existing: str | None) -> None:
    """Joining by oneself, through a public container or an approved request. A removed or suspended member
    needs an administrator."""
    if existing == ACTIVE:
        raise Blocked("already_member", "You are already a member.")
    if existing == SUSPENDED:
        raise Blocked("member_suspended", "Your membership here is suspended.")
    if existing == REMOVED:
        raise Blocked("member_removed", "You were removed from this container. Ask for an invitation.")


def check_admitted(existing: str | None) -> None:
    """Being let in by an administrator or an invitation: only a suspended membership stands in the way."""
    if existing == ACTIVE:
        raise Blocked("already_member", "Already a member.")
    if existing == SUSPENDED:
        raise Blocked("member_suspended", "This membership is suspended. Restore it instead.")


MEMBER_CHANGES = {
    "suspend": ({ACTIVE}, SUSPENDED),
    "restore": ({SUSPENDED}, ACTIVE),
    "remove": ({ACTIVE, SUSPENDED}, REMOVED),
    "leave": ({ACTIVE}, LEFT),
}


def member_change(status: str, action: str) -> str:
    allowed, to = MEMBER_CHANGES[action]
    if status not in allowed:
        raise Blocked(f"cannot_{action}", f"This membership cannot be changed that way now ({status}).")
    return to


CONTAINER_CHANGES = {
    "suspend": ({ACTIVE}, SUSPENDED),
    "archive": ({ACTIVE, SUSPENDED}, "archived"),
    "restore": ({SUSPENDED, "archived"}, ACTIVE),
}


def container_change(status: str, action: str) -> str:
    allowed, to = CONTAINER_CHANGES[action]
    if status not in allowed:
        raise Blocked(f"cannot_{action}", f"This container cannot be changed that way now ({status}).")
    return to


# Invitations ---------------------------------------------------------------------------------------------------

def invitation_refusal(inv: Invitation, person_id, verified_emails: Iterable[str], now: datetime) -> str | None:
    """None when this person may use the invitation now, else a code saying why not."""
    if inv.status != PENDING:
        return f"invitation_{inv.status}"
    if inv.expires_at is not None and inv.expires_at <= now:
        return "invitation_expired"
    if inv.max_uses is not None and inv.uses >= inv.max_uses:
        return "invitation_used"
    if inv.type == ACTOR and inv.invitee_id != person_id:
        return "invitation_for_someone_else"
    if inv.type == EMAIL and inv.email.lower() not in {e.lower() for e in verified_emails}:
        return "invitation_for_someone_else"
    return None


def normalise_email(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if len(cleaned) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned):
        raise Rejected("email", "invalid")
    return cleaned


