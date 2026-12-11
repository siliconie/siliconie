"""Operations for platform staff (the ``platform`` audience, in the root): the kind taxonomy, any container,
roots, moves, templates, and builds waiting for approval."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, Page, command, page_of, query

from ..application import containers, kinds, templates
from ..application.ports import store
from ..domain.entities import APPROVE, REJECT, RETURN
from . import shapes

PLATFORM = ["platform"]
KINDS, TEMPLATES = "container.kind.manage", "container.template.manage"
READ, MANAGE, BUILDS = "container.platform.read", "container.platform.manage", "container.build.approve"
PERMISSIONS = [KINDS, TEMPLATES, READ, MANAGE, BUILDS]


def _set(data: Any, skip: tuple[str, ...] = ()) -> dict[str, Any]:
    return {k: v for k, v in dataclasses.asdict(data).items() if v is not None and k not in skip}


# Kinds ---------------------------------------------------------------------------------------------------------

@dataclass
class NewKind:
    code: str
    name: str
    parent: str | None = None
    abstract: bool = False
    can_be_root: bool = False
    parents: list[str] = field(default_factory=list)
    isolates: bool = False
    defaults: dict[str, Any] = field(default_factory=dict)


@command("container.kind.create", permission=KINDS, audiences=PLATFORM)
def create_kind(ctx: Context, data: NewKind) -> dict[str, Any]:
    """Add a kind to the taxonomy."""
    return shapes.kind(kinds.define(ctx, **dataclasses.asdict(data)))


@dataclass
class KindChange:
    code: str
    name: str | None = None
    parent: str | None = None
    abstract: bool | None = None
    can_be_root: bool | None = None
    parents: list[str] | None = None
    isolates: bool | None = None
    defaults: dict[str, Any] | None = None


@command("container.kind.update", permission=KINDS, audiences=PLATFORM)
def update_kind(ctx: Context, data: KindChange) -> dict[str, Any]:
    return shapes.kind(kinds.update(ctx, data.code, _set(data, ("code",))))


@dataclass
class KindCode:
    code: str


@command("container.kind.archive", permission=KINDS, audiences=PLATFORM)
def archive_kind(ctx: Context, data: KindCode) -> dict[str, Any]:
    """Archive a kind: no new containers of it can be made."""
    return shapes.kind(kinds.set_status(ctx, data.code, True))


@command("container.kind.restore", permission=KINDS, audiences=PLATFORM)
def restore_kind(ctx: Context, data: KindCode) -> dict[str, Any]:
    return shapes.kind(kinds.set_status(ctx, data.code, False))


@query("container.kind.tree", permission=KINDS, audiences=PLATFORM)
def kind_tree(ctx: Context) -> list[dict[str, Any]]:
    """The whole taxonomy, archived kinds included."""
    return kinds.tree()


# Containers ----------------------------------------------------------------------------------------------------

@dataclass
class Find(Page):
    text: str = ""
    kind: str = ""
    status: str = ""


@query("container.find", permission=READ, audiences=PLATFORM)
def find(ctx: Context, data: Find) -> dict[str, Any]:
    """Any container, by name, kind or status."""
    def fetch(after, limit):
        return store().containers.search(after, limit, text=data.text, kind=data.kind, status=data.status)

    return page_of(ctx, fetch, data, shapes.brief)


@dataclass
class Tree(Page):
    id: UUID | None = None


@query("container.tree", permission=READ, audiences=PLATFORM)
def tree(ctx: Context, data: Tree) -> dict[str, Any]:
    """Every container below one (the root when no id is given)."""
    top = containers.get(data.id or ctx.container.id)

    def fetch(after, limit):
        return store().containers.below(top.path, after, limit)

    return page_of(ctx, fetch, data, shapes.brief)


@dataclass
class ContainerId:
    id: UUID


@query("container.inspect", permission=READ, audiences=PLATFORM)
def inspect(ctx: Context, data: ContainerId) -> dict[str, Any]:
    """Any container in full."""
    return shapes.container(containers.get(data.id))


@dataclass
class StartFrom:
    code: str
    name: str = ""
    slug: str = ""
    owner: UUID | None = None


@command("container.template.build_for", permission=MANAGE, audiences=PLATFORM)
def build_for(ctx: Context, data: StartFrom) -> dict[str, Any]:
    """Start a place that stands on its own from a template, optionally for its first owner. There is no starting
    one from a bare kind: a template brings the settings, parts and licences the place needs."""
    return shapes.container(templates.build_for(ctx, data.code, owner=data.owner, name=data.name, slug=data.slug))


def _status(action: str):
    @command(f"container.{action}", permission=MANAGE, audiences=PLATFORM)
    def change(ctx: Context, data: ContainerId) -> dict[str, Any]:
        return shapes.brief(containers.change_status(ctx, containers.get(data.id), action))

    change.__name__ = change.__qualname__ = action
    change.__doc__ = f"{action.capitalize()} any container."
    return change


suspend, archive, restore = _status("suspend"), _status("archive"), _status("restore")


@dataclass
class Move:
    id: UUID
    parent: UUID


@command("container.move", permission=MANAGE, audiences=PLATFORM)
def move(ctx: Context, data: Move) -> dict[str, Any]:
    """Put a container, and everything inside it, under another."""
    return shapes.brief(containers.move(ctx, containers.get(data.id), containers.get(data.parent)))


# Templates -----------------------------------------------------------------------------------------------------

@dataclass
class NewTemplate:
    code: str
    name: str
    kind: str
    description: str = ""
    visibility: str = "protected"
    settings: dict[str, Any] = field(default_factory=dict)
    entitlements: list[str] = field(default_factory=list)
    needs_approval: bool = False
    requirements: dict[str, Any] = field(default_factory=dict)
    standalone: bool | None = None  # these three, when left out, start from what the kind allows
    inside: str | None = None
    parents: list[str] | None = None


@command("container.template.define", permission=TEMPLATES, audiences=PLATFORM)
def define_template(ctx: Context, data: NewTemplate) -> dict[str, Any]:
    """A new blueprint: the kind, settings and entitlements of its top container. Add children after."""
    return templates.describe(templates.define(ctx, **dataclasses.asdict(data)), options=True)


@dataclass
class TemplateChange:
    code: str
    name: str | None = None
    kind: str | None = None
    description: str | None = None
    visibility: str | None = None
    settings: dict[str, Any] | None = None
    entitlements: list[str] | None = None
    needs_approval: bool | None = None
    requirements: dict[str, Any] | None = None
    standalone: bool | None = None
    inside: str | None = None
    parents: list[str] | None = None
    status: str | None = None


@command("container.template.update", permission=TEMPLATES, audiences=PLATFORM)
def update_template(ctx: Context, data: TemplateChange) -> dict[str, Any]:
    """Change a template, or archive it (``status``)."""
    return templates.describe(templates.update(ctx, data.code, _set(data, ("code",))), options=True)


@dataclass
class TemplateChild:
    code: str
    child: str
    order: int = 0
    name: str = ""


@command("container.template.add_child", permission=TEMPLATES, audiences=PLATFORM)
def add_template_child(ctx: Context, data: TemplateChild) -> dict[str, Any]:
    """Another template, built inside this one. Refused when it would make a loop."""
    templates.add_child(ctx, data.code, data.child, order=data.order, name=data.name)
    return templates.describe(templates.get(data.code), options=True)


@dataclass
class RemoveChild:
    code: str
    id: UUID


@command("container.template.remove_child", permission=TEMPLATES, audiences=PLATFORM)
def remove_template_child(ctx: Context, data: RemoveChild) -> dict[str, Any]:
    templates.remove_child(ctx, data.code, data.id)
    return templates.describe(templates.get(data.code), options=True)


@query("container.template.all", permission=TEMPLATES, audiences=PLATFORM)
def all_templates(ctx: Context) -> list[dict[str, Any]]:
    """Every template, archived ones included."""
    return [templates.describe(t, options=True) for t in templates.listed(include_archived=True)]


@dataclass
class Builds(Page):
    status: str = "pending"  # pending, returned, built, rejected or withdrawn; empty: all


@query("container.build.list", permission=BUILDS, audiences=PLATFORM)
def list_builds(ctx: Context, data: Builds) -> dict[str, Any]:
    """Template builds waiting for approval (or others, by ``status``)."""
    def fetch(after, limit):
        return store().builds.page(after, limit, status=data.status)

    return page_of(ctx, fetch, data, lambda b: shapes.build(b, templates.template_of(b)))


@dataclass
class BuildId:
    id: UUID


@query("container.build.show", permission=BUILDS, audiences=PLATFORM)
def show_build(ctx: Context, data: BuildId) -> dict[str, Any]:
    """A build with its review history and what met its template's requirements, such as the applicant's answers
    to an application form."""
    b = store().builds.get(data.id)
    if b is None:
        raise NotFound(code="build_not_found")
    return shapes.build_detail(b, templates.template_of(b), store().builds.notes(b.id),
                               templates.evidence_shown(ctx, b))


@dataclass
class Decision:
    id: UUID
    note: str = ""  # shown to the applicant


@command("container.build.approve", permission=BUILDS, audiences=PLATFORM)
def approve_build(ctx: Context, data: Decision) -> dict[str, Any]:
    """Approve a build: the tree is made at once, for the person who asked."""
    return shapes.build(templates.decide(ctx, data.id, APPROVE, data.note))


@command("container.build.reject", permission=BUILDS, audiences=PLATFORM)
def reject_build(ctx: Context, data: Decision) -> dict[str, Any]:
    """Turn a build down. Say why in ``note``: the applicant sees it."""
    return shapes.build(templates.decide(ctx, data.id, REJECT, data.note))


@command("container.build.return", permission=BUILDS, audiences=PLATFORM)
def return_build(ctx: Context, data: Decision) -> dict[str, Any]:
    """Send a build back to its applicant to change something, such as an answer, and send it again. Say what in
    ``note``."""
    return shapes.build(templates.decide(ctx, data.id, RETURN, data.note))


OPERATIONS = [create_kind, update_kind, archive_kind, restore_kind, kind_tree, find, tree, inspect, build_for,
              suspend, archive, restore, move, define_template, update_template, add_template_child,
              remove_template_child, all_templates, list_builds, show_build, approve_build, reject_build,
              return_build]

