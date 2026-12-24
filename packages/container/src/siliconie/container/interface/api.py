"""What other packages may use of container, called in-process from inside their own operations. Answers are
plain summaries, never container's records.

    from siliconie.container.interface import api as containers

    if containers.is_member(person_id, ctx.container.id, through_ancestors=True):
        ...
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import NotFound

from ..application import kinds, members
from ..application.kinds import ContainerKind  # noqa: F401 - the contract a package's kinds implement
from ..domain import rules
from ..application.ports import (MemberGuard, RoleGuard, TemplateRequirement,  # noqa: F401 - contracts others implement
                                 store)
from ..domain.entities import ACTIVE, Container

MAX_BATCH = 500


@dataclass(frozen=True)
class BuildSummary:
    """A request to build a template: who asked, what, where, and how it stands."""

    id: UUID
    person: UUID
    template: str  # the template's code
    template_name: str
    status: str
    parent: UUID | None  # where the place is to be built
    container: UUID | None  # the place, once built


@dataclass(frozen=True)
class ContainerSummary:
    id: UUID
    kind: str
    slug: str
    name: str
    display_name: str
    visibility: str
    status: str
    parent: UUID | None
    path: tuple[UUID, ...]
    actor: UUID | None  # the represented actor that stands for the container

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


@dataclass(frozen=True)
class MembershipSummary:
    container: UUID
    member: UUID
    status: str
    origin: str

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


def _summary(c: Container) -> ContainerSummary:
    return ContainerSummary(c.id, c.kind, c.slug, c.name, c.display_name, c.visibility, c.status, c.parent_id,
                            tuple(c.path), c.actor_id)


def container_of(container_id: UUID) -> ContainerSummary | None:
    found = store().containers.get(container_id)
    return None if found is None else _summary(found)


def containers_of(ids: Iterable[UUID]) -> dict[UUID, ContainerSummary]:
    """Summaries by id, at most 500 at a time. Ids not found are left out."""
    wanted = list(dict.fromkeys(ids))
    if len(wanted) > MAX_BATCH:
        raise ValueError(f"ask for at most {MAX_BATCH} containers at a time")
    return {c.id: _summary(c) for c in store().containers.many(wanted)}


def names(ids: Iterable[Any]) -> dict[UUID, str]:
    """Each place's name as others see it: its display name, else its name. Ids not found are left out."""
    wanted = [as_id for as_id in (_uuid(i) for i in ids) if as_id is not None]
    found: dict[UUID, str] = {}
    for start in range(0, len(wanted), MAX_BATCH):
        for c in containers_of(wanted[start:start + MAX_BATCH]).values():
            found[c.id] = c.display_name or c.name
    return found


def with_names(found: Any, *fields: str) -> Any:
    """Adds ``<field>_name`` beside each of these place-id fields: in one answer, a list of them, or a page's
    items. One lookup for all of them. A place not found gets an empty name."""
    rows = found["items"] if isinstance(found, dict) and isinstance(found.get("items"), list) else (
        found if isinstance(found, list) else [found])
    rows = [r for r in rows if isinstance(r, dict)]
    known = names(r.get(f) for r in rows for f in fields)
    for r in rows:
        for f in fields:
            if f in r:
                place = _uuid(r[f])
                r[f"{f}_name"] = known.get(place, "") if place else None
    return found


def _uuid(value: Any) -> UUID | None:
    if value is None or value == "":
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        return None


def root() -> ContainerSummary | None:
    """The platform's root: the top-level place of kind "platform", else the first one made."""
    roots = store().containers.roots()
    return _summary(roots[0]) if roots else None


def children(container_id: UUID, limit: int = 1000) -> list[ContainerSummary]:
    return [_summary(c) for c in store().containers.children(container_id, None, limit)]


def ancestors(container_id: UUID) -> list[ContainerSummary]:
    """The containers above, the root first."""
    found = store().containers.get(container_id)
    if found is None:
        return []
    rows = {c.id: c for c in store().containers.many(found.path[:-1])}
    return [_summary(rows[i]) for i in found.path[:-1] if i in rows]


def descendants(container_id: UUID, limit: int = 1000) -> list[ContainerSummary]:
    found = store().containers.get(container_id)
    return [] if found is None else [_summary(c) for c in store().containers.below(found.path, None, limit)]


def is_member(person_id: UUID, container_id: UUID, *, through_ancestors: bool = False) -> bool:
    """Whether the person is an active member here, or with ``through_ancestors``, here or anywhere above."""
    if not through_ancestors:
        m = store().memberships.get(container_id, person_id)
        return m is not None and m.status == ACTIVE
    found = store().containers.get(container_id)
    return found is not None and store().memberships.any_active(person_id, found.path)


def admit(ctx: Any, container_id: UUID, person_id: UUID) -> bool:
    """Add a person as a member, as an administrator would. For setup code, such as making the first
    administrator, whose person was invited rather than signed up. False when they already were a member."""
    if is_member(person_id, container_id):
        return False
    found = store().containers.get(container_id)
    if found is None:
        raise NotFound(code="container_not_found")
    members.add(ctx, found, person_id, ())
    return True


def places_named(text: str, limit: int = 200) -> list[UUID]:
    """The containers whose name or display name has ``text`` in it, or whose slug starts with it: for finding
    a business's records by its name."""
    return [c.id for c in store().containers.search(None, limit, text=text)]


def member_ids(container_id: UUID, limit: int = 10000) -> list[UUID]:
    return store().memberships.member_ids(container_id, limit)


def memberships_of(person_id: UUID, *, status: str = ACTIVE, limit: int = 10000) -> list[MembershipSummary]:
    return [MembershipSummary(m.container_id, m.member_id, m.status, m.origin)
            for m in store().memberships.of_member(person_id, None, limit, status=status)]


def sync_kinds() -> list[str]:
    """Write every kind installed packages declare as a type into the kind table; the codes added. A package
    ships a kind by declaring a type below ``container`` and a plug-in of ``container.kind`` that serves it."""
    return kinds.sync()


def kind_type(code: str) -> str | None:
    """The type a kind is declared as, such as ``container.organisation``; None for a kind staff added."""
    return kinds.type_of(code)


def kind_is_a(code: str, base: str) -> bool:
    """Whether a kind is ``base`` or a kind below it, by the kind tree staff and packages keep."""
    return base in rules.lineage(code, store().kinds.all())


def ensure_kind(code: str, name: str, *, package: str, **options: Any) -> bool:
    """Add a kind that no package declares as a type, the first time it is asked for. True when it was added.
    A package that ships a kind declares it as a type instead (see ``sync_kinds``)."""
    if store().kinds.get(code) is not None:
        return False
    kinds.define(None, code=code, name=name, package=package, **options)
    return True


def build_of(build_id: UUID) -> BuildSummary | None:
    """A request to build a template, or None."""
    from ..application import templates

    found = store().builds.get(build_id)
    if found is None:
        return None
    t = templates.template_of(found)
    return BuildSummary(id=found.id, person=found.person_id, template=t.code if t else "",
                        template_name=t.name if t else "", status=found.status, parent=found.parent_id,
                        container=found.container_id)
