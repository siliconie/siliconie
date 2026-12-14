"""Making, changing, moving and finding containers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.kernel.settings import explain, resolve

from siliconie.identity.interface import api as identity

from ..domain import rules
from ..domain.entities import ARCHIVED, CREATOR, PROTECTED, Container, Membership
from ..domain.errors import Blocked, Rejected
from . import kinds as kinds_
from .directory import ref_of
from .events import Created, MemberJoined, Moved, StatusChanged, Updated
from .ports import now, refusals, store

SLUG_TRIES = 50
OWNER_ROLES = ("owner",)


def get(container_id: UUID) -> Container:
    found = store().containers.get(container_id)
    if found is None:
        raise NotFound(code="container_not_found")
    return found


def setting(key: str, container: Container) -> Any:
    """A setting's value as it applies to this container."""
    return resolve(key, ref_of(list(container.path)))


def depth_limit(parent: Container) -> tuple[int, int]:
    """How deep places may go under ``parent``: the limit, and how many levels above the place that set it lie
    outside the count. Depth is counted from the place that set the limit, as 1, so a template's limit means the
    same wherever it is built."""
    found = explain("container.depth.max", ref_of(list(parent.path)))
    start = parent.path.index(found.source) if found.source in parent.path else 0
    return int(found.value or 0), start


def _free_slug(parent_id: UUID | None, name: str) -> str:
    base = rules.slugify(name)
    containers = store().containers
    for n in range(1, SLUG_TRIES + 1):
        candidate = base if n == 1 else f"{base[:58]}-{n}"
        if containers.by_slug(parent_id, candidate) is None:
            return candidate
    return f"{base[:50]}-{new_id().hex[:8]}"


def create(ctx: Context, *, kind: str, name: str, parent: Container | None, slug: str = "",
           visibility: str = PROTECTED, description: str = "", display_name: str = "",
           creator: UUID | None = None, settings: dict[str, Any] | None = None, origin: tuple[str, str] = ("", ""),
           origin_version: int | None = None, entitlements: Iterable[str] = (), template: str = "",
           placed: bool = False) -> Container:
    """Make a container. Its creator, when given, becomes its first member, as an owner. ``placed``: a template
    already decided it may go here, so the kind's own placement rules are not asked."""
    s = store()
    with refusals():
        kinds = s.kinds.all()
        if placed:
            k = rules.check_kind(kinds.get(kind))
        else:
            k = rules.check_placement(kinds.get(kind), kinds, parent.kind if parent else None)
        name = rules.check_name(name)
        display_name = rules.check_name(display_name, "display_name", required=False)
        description = rules.check_description(description)
        visibility = rules.check_visibility(visibility)
        slug = rules.check_slug(slug) if slug else _free_slug(parent.id if parent else None, name)
        if parent is not None:
            if not parent.active:
                raise Blocked("parent_not_active", "The container above is not active.")
            max_depth, start = depth_limit(parent)
            rules.check_child(depth=len(parent.path) + 1 - start, max_depth=max_depth,
                              children=s.containers.count_children(parent.id),
                              max_children=setting("container.children.max", parent),
                              lineage_codes=rules.lineage(k.code, kinds),
                              allowed=setting("container.children.kinds", parent))
    at = now()
    cid = new_id()
    container = Container(id=cid, kind=k.code, path=[*(parent.path if parent else []), cid], slug=slug, name=name,
                          parent_id=parent.id if parent else None, display_name=display_name,
                          description=description, visibility=visibility, origin_type=origin[0],
                          origin_id=origin[1], origin_version=origin_version, created_by=creator, created_at=at,
                          updated_at=at)
    if not s.containers.add(container):
        raise _taken()
    values = {**rules.defaults(k.code, kinds), **(settings or {})}
    if values:
        s.settings.apply(cid, values, ctx.actor.id)
    container.actor_id = identity.represent("container", str(cid), name).id
    s.containers.save(container)
    kinds_.hook(k.code).on_create(ctx, container)
    ctx.changed("name", "kind", resource=cid)
    ctx.emit(Created(container=cid, parent=container.parent_id, kind=k.code, creator=creator, template=template,
                     entitlements=tuple(entitlements)))
    if creator is not None:
        s.memberships.add(Membership(id=new_id(), container_id=cid, member_id=creator, origin=CREATOR,
                                     joined_at=at, changed_by=creator))
        ctx.emit(MemberJoined(container=cid, member=creator, member_kind="person", origin=CREATOR,
                              roles=OWNER_ROLES))
    return s.containers.get(cid) or container


def _taken() -> Invalid:
    return Invalid(fields={"slug": "taken"})


UPDATABLE = ("name", "display_name", "description", "visibility", "slug", "avatar_file_id", "metadata")


def update(ctx: Context, container: Container, changes: dict[str, Any], *, version: int | None = None) -> Container:
    """Change a container's profile. With ``version``, refuse when someone changed it since."""
    changes = {k: v for k, v in changes.items() if k in UPDATABLE and v is not None}
    with refusals():
        if "name" in changes:
            changes["name"] = rules.check_name(changes["name"])
        if "display_name" in changes:
            changes["display_name"] = rules.check_name(changes["display_name"], "display_name", required=False)
        if "description" in changes:
            changes["description"] = rules.check_description(changes["description"])
        if "visibility" in changes:
            changes["visibility"] = rules.check_visibility(changes["visibility"])
        if "slug" in changes:
            changes["slug"] = rules.check_slug(changes["slug"])
        if "metadata" in changes and not isinstance(changes["metadata"], dict):
            raise Rejected("metadata", "object_expected")
    changed = [k for k, v in changes.items() if getattr(container, k) != v]
    if not changed:
        return container
    for k in changed:
        setattr(container, k, changes[k])
    container.updated_at = now()
    if not store().containers.save(container, expected=version):
        if "slug" in changed and store().containers.by_slug(container.parent_id, container.slug) is not None:
            raise _taken()
        raise Conflict(code="stale_version")
    if "name" in changed and container.actor_id is not None:
        identity.update_represented(container.actor_id, display_name=container.name)
    ctx.changed(*changed, resource=container.id)
    ctx.emit(Updated(container=container.id, fields=tuple(sorted(changed))))
    return store().containers.get(container.id) or container


def change_status(ctx: Context, container: Container, action: str) -> Container:
    """Suspend, archive or restore a container. Never the container the request runs in, so never the root
    from the platform audience."""
    with refusals():
        if container.id == ctx.container.id:
            raise Blocked("own_container", "Work on this container from the one above it.")
        to = rules.container_change(container.status, action)
    before = container.status
    container.status, container.updated_at = to, now()
    store().containers.save(container)
    if container.actor_id is not None:
        identity.update_represented(container.actor_id, archived=to == ARCHIVED)
    kinds_.hook(container.kind).on_status(ctx, container, before)
    ctx.changed("status", resource=container.id)
    ctx.emit(StatusChanged(container=container.id, status=to, before=before))
    return container


def move(ctx: Context, container: Container, new_parent: Container) -> Container:
    """Put a container, and everything inside it, under another parent."""
    s = store()
    with refusals():
        if container.is_root:
            raise Blocked("root_container", "A root cannot be moved.")
        if container.parent_id == new_parent.id:
            return container
        if not new_parent.active:
            raise Blocked("parent_not_active", "The new parent is not active.")
        kinds = s.kinds.all()
        rules.check_placement(kinds.get(container.kind), kinds, new_parent.kind)
        max_depth, start = depth_limit(new_parent)
        rules.check_move(tuple(container.path), tuple(new_parent.path), height=s.containers.height(container.path),
                         max_depth=max_depth, outside=start)
        rules.check_child(depth=len(new_parent.path) + 1, max_depth=0,
                          children=s.containers.count_children(new_parent.id),
                          max_children=setting("container.children.max", new_parent),
                          lineage_codes=rules.lineage(container.kind, kinds),
                          allowed=setting("container.children.kinds", new_parent))
        if s.containers.by_slug(new_parent.id, container.slug) is not None:
            raise Rejected("slug", "taken")
    old_parent = container.parent_id
    s.containers.move(container, [*new_parent.path, container.id])
    ctx.changed("parent", resource=container.id)
    ctx.emit(Moved(container=container.id, old_parent=old_parent, new_parent=new_parent.id))
    return s.containers.get(container.id) or container


def by_address(address: str) -> Container | None:
    """The container at ``acme/sales``: a root's slug, then each child's."""
    with refusals():
        parts = rules.parse_address(address)
    found, parent = None, None
    for part in parts:
        found = store().containers.by_slug(parent, part)
        if found is None:
            return None
        parent = found.id
    return found


def is_member(person_id: UUID | None, container: Container) -> bool:
    if person_id is None:
        return False
    m = store().memberships.get(container.id, person_id)
    return m is not None and m.active


def belongs(person_id: UUID | None, container: Container) -> bool:
    """Whether a person is an active member of this container or of one above it, inside its isolation boundary:
    where roles reach it, as authority decides them. The platform's root (the first root made) does not count for
    the places under it, for everyone is in it."""
    if person_id is None:
        return False
    path = list(container.path)
    ref = ref_of(path)
    reach = path[path.index(ref.boundary):] if ref is not None and ref.boundary in path else path[-1:]
    if len(reach) > 1 and reach[0] == path[0]:
        if store().containers.first_root_id() == reach[0]:
            reach = reach[1:]
    return store().memberships.any_active(person_id, reach)


def visible(person_id: UUID | None, container: Container) -> bool:
    """Whether a person may see that a container exists: it is listed, or they belong to it or to one above it
    (see ``belongs``). An archived one shows only to its own members."""
    if container.status == ARCHIVED:
        return is_member(person_id, container)
    return rules.discoverable(container.visibility) or belongs(person_id, container)


def ancestors(container: Container) -> list[Container]:
    """The containers above, the root first."""
    rows = {c.id: c for c in store().containers.many(container.path[:-1])}
    return [rows[i] for i in container.path[:-1] if i in rows]

