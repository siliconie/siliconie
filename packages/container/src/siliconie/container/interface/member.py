"""Operations for anyone signed in (the ``member`` audience): their own containers, finding containers, joining,
asking to join, invitations, leaving, and building a template as a workspace of their own."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, Page, command, page_of, query

from ..application import containers, invitations, members, requests, templates
from ..application.ports import refusals, store
from ..domain import rules
from ..domain.entities import ACTIVE, PROTECTED, PUBLIC
from ..domain.errors import Blocked
from . import shapes

MEMBER = ["member"]
DISCOVER, READ, JOIN = "container.discover", "container.read", "container.join"
WORKSPACE, TEMPLATE = "container.workspace.create", "container.template.use"
PERMISSIONS = [DISCOVER, READ, JOIN, WORKSPACE, TEMPLATE]
MAX_MINE = 10000


def _here(ctx: Context):
    return containers.get(ctx.container.id)


def _workspaces_open(ctx: Context) -> None:
    if not ctx.settings("container.workspaces.open"):
        with refusals():
            raise Blocked("workspaces_closed", "New workspaces cannot be made here.")


@dataclass
class NewWorkspace:
    kind: str
    name: str
    slug: str = ""
    visibility: str = "private"
    description: str = ""


@command("container.workspace.create", permission=WORKSPACE, audiences=MEMBER)
def create_workspace(ctx: Context, data: NewWorkspace) -> dict[str, Any]:
    """Make a workspace of your own: a container that stands on its own, with you as its owner."""
    _workspaces_open(ctx)
    return shapes.container(containers.create(ctx, kind=data.kind, name=data.name, parent=None, slug=data.slug,
                                              visibility=data.visibility, description=data.description,
                                              creator=ctx.actor.id))


@dataclass
class Mine(Page):
    status: str = ACTIVE


@query("container.mine", permission=READ, audiences=MEMBER)
def mine(ctx: Context, data: Mine) -> dict[str, Any]:
    """Every container you belong to."""
    s = store()

    def fetch(after, limit):
        return s.memberships.of_member(ctx.actor.id, after, limit, status=data.status)

    page = page_of(ctx, fetch, data, shapes.membership)
    found = {c.id: c for c in s.containers.many([m["container"] for m in page["items"]])}
    for item in page["items"]:
        c = found.get(item["container"])
        item["container"] = shapes.brief(c) if c else None
    return page


@query("container.show", permission=READ, audiences=MEMBER)
def show(ctx: Context) -> dict[str, Any]:
    """This container, and your place in it."""
    here = _here(ctx)
    m = store().memberships.get(here.id, ctx.actor.id)
    return {**shapes.container(here), "membership": shapes.membership(m) if m else None}


@dataclass
class Address:
    address: str


@query("container.by_address", permission=DISCOVER, audiences=MEMBER)
def by_address(ctx: Context, data: Address) -> dict[str, Any]:
    """The container at an address such as ``acme/sales``."""
    found = containers.by_address(data.address)
    if found is None or not containers.visible(ctx.actor.id, found):
        raise NotFound(code="container_not_found")
    return shapes.brief(found)


@dataclass
class Search(Page):
    text: str = ""
    kind: str = ""


@query("container.search", permission=DISCOVER, audiences=MEMBER)
def search(ctx: Context, data: Search) -> dict[str, Any]:
    """Containers anyone may find (public and protected ones), by name."""
    def fetch(after, limit):
        return store().containers.search(after, limit, text=data.text, kind=data.kind, status=ACTIVE,
                                         visibilities=[PUBLIC, PROTECTED])

    return page_of(ctx, fetch, data, shapes.brief)


@query("container.children", permission=READ, audiences=MEMBER)
def children(ctx: Context, data: Page) -> dict[str, Any]:
    """The containers inside this one that you may see: listed ones, private ones you belong to, and every one a
    membership here or above reaches."""
    s, here = store(), _here(ctx)
    if containers.belongs(ctx.actor.id, here):
        return page_of(ctx, _seen(ctx, lambda after, limit: s.containers.children(
            here.id, after, limit, statuses=[ACTIVE])), data, shapes.brief)

    mine = [m.container_id for m in s.memberships.of_member(ctx.actor.id, None, MAX_MINE, status=ACTIVE)]

    def fetch(after, limit):
        return s.containers.children(here.id, after, limit, visibilities=[PUBLIC, PROTECTED], or_ids=mine,
                                     statuses=[ACTIVE])

    return page_of(ctx, fetch, data, shapes.brief)


def _seen(ctx: Context, rows):
    """A page fetcher that keeps only the containers the caller may see, reading on until the page is full."""
    def fetch(after, limit):
        out, cursor = [], after
        while len(out) < limit:
            found = rows(cursor, limit * 2)
            if not found:
                break
            out += [c for c in found if containers.visible(ctx.actor.id, c)]
            cursor = str(found[-1].id)
        return out[:limit]

    return fetch


@query("container.ancestors", permission=READ, audiences=MEMBER)
def ancestors(ctx: Context) -> list[dict[str, Any]]:
    """The containers above this one, the root first."""
    return [shapes.brief(c) for c in containers.ancestors(_here(ctx))]


@query("container.descendants", permission=READ, audiences=MEMBER)
def descendants(ctx: Context, data: Page) -> dict[str, Any]:
    """Every container below this one that you may see."""
    here = _here(ctx)
    return page_of(ctx, _seen(ctx, lambda after, limit: store().containers.below(here.path, after, limit)), data,
                   shapes.brief)


@query("container.kind.list", permission=DISCOVER, audiences=MEMBER)
def kind_list(ctx: Context) -> list[dict[str, Any]]:
    """The kinds of container that can be made."""
    return [shapes.kind(k) for k in sorted(store().kinds.all().values(), key=lambda k: k.code)
            if k.active and not k.abstract]


@command("container.join", permission=JOIN, audiences=MEMBER)
def join(ctx: Context) -> dict[str, Any]:
    """Join this container, when it is public."""
    return shapes.membership(members.join(ctx, _here(ctx)))


@command("container.leave", permission=JOIN, audiences=MEMBER)
def leave(ctx: Context) -> dict[str, Any]:
    """Stop being a member of this container."""
    return shapes.membership(members.leave(ctx, _here(ctx)))


@dataclass
class Ask:
    note: str = ""


@command("container.join_request.make", permission=JOIN, audiences=MEMBER)
def make_request(ctx: Context, data: Ask) -> dict[str, Any]:
    """Ask to join this container, when it is protected."""
    return shapes.join_request(requests.make(ctx, _here(ctx), data.note))


@query("container.join_request.mine", permission=JOIN, audiences=MEMBER)
def my_request(ctx: Context) -> dict[str, Any] | None:
    """Your latest request to join this container."""
    found = requests.mine(ctx, _here(ctx))
    return shapes.join_request(found) if found else None


@command("container.join_request.withdraw", permission=JOIN, audiences=MEMBER)
def withdraw_request(ctx: Context) -> dict[str, Any]:
    return shapes.join_request(requests.withdraw(ctx, _here(ctx)))


@dataclass
class Code:
    code: str


@query("container.invitation.show", permission=JOIN, audiences=MEMBER)
def show_invitation(ctx: Context, data: Code) -> dict[str, Any]:
    """What an invitation to this container offers."""
    inv = invitations.by_code(ctx, data.code)
    here = _here(ctx)
    return {"container": shapes.brief(here), **shapes.invitation(inv, email=False)}


@query("container.invitation.find", permission=JOIN, audiences=MEMBER)
def find_invitation(ctx: Context, data: Code) -> dict[str, Any]:
    """Which place an invitation code opens, from anywhere: then show, accept or decline it there."""
    inv = invitations.find(data.code)
    return {"container": shapes.brief(containers.get(inv.container_id)), **shapes.invitation(inv, email=False)}


@query("container.invitation.mine", permission=JOIN, audiences=MEMBER)
def my_invitations(ctx: Context) -> list[dict[str, Any]]:
    """The open invitations made for me, by name or to one of my verified emails, with the place each opens."""
    return [{"container": shapes.brief(c), **shapes.invitation(i, email=False)} for i, c in invitations.for_me(ctx)]


@dataclass
class Answer:
    id: UUID
    accept: bool


@command("container.invitation.respond", permission=JOIN, audiences=MEMBER)
def respond_invitation(ctx: Context, data: Answer) -> dict[str, Any]:
    """Say yes or no to an invitation made for me, from anywhere: it needs no code."""
    inv, container = invitations.respond(ctx, data.id, accept=data.accept)
    return {"container": shapes.brief(container), **shapes.invitation(inv, email=False)}


@command("container.invitation.accept", permission=JOIN, audiences=MEMBER)
def accept_invitation(ctx: Context, data: Code) -> dict[str, Any]:
    """Join this container with an invitation."""
    return shapes.membership(invitations.accept(ctx, _here(ctx), data.code))


@command("container.invitation.decline", permission=JOIN, audiences=MEMBER)
def decline_invitation(ctx: Context, data: Code) -> dict[str, Any]:
    return shapes.invitation(invitations.decline(ctx, data.code), email=False)


@query("container.template.list", permission=TEMPLATE, audiences=MEMBER)
def template_list(ctx: Context) -> list[dict[str, Any]]:
    """The templates you can build from."""
    return [{"code": t.code, "name": t.name, "kind": t.kind, "description": t.description,
             "needs_approval": t.needs_approval} for t in templates.listed()]


@dataclass
class TemplateCode:
    code: str
    inside: bool = False


@query("container.template.show", permission=TEMPLATE, audiences=MEMBER)
def template_show(ctx: Context, data: TemplateCode) -> dict[str, Any]:
    """A template, and what would stop it being built: as a workspace, or with ``inside``, in this container."""
    t = templates.get(data.code)
    if t.status != ACTIVE:
        raise NotFound(code="template_not_found")
    problems = templates.problems(ctx, t, _here(ctx) if data.inside else None)
    return {**templates.describe(t), "problems": problems, "reasons": templates.reasons(problems, ctx.locale),
            "asks": templates.asked(ctx, t)}


@dataclass
class BuildWorkspace:
    code: str
    name: str = ""
    slug: str = ""
    note: str = ""  # for platform staff, when the template needs their approval


@command("container.template.build", permission=TEMPLATE, audiences=MEMBER)
def build(ctx: Context, data: BuildWorkspace) -> dict[str, Any]:
    """Build a template as a workspace of your own. A template that needs approval waits for platform staff: fill
    its application form first, when it has one (``template.show`` names what it requires)."""
    _workspaces_open(ctx)
    with refusals():
        if data.slug:
            rules.check_slug(data.slug)
    return templates.build(ctx, data.code, name=data.name, slug=data.slug, note=data.note)


@dataclass
class MyBuilds(Page):
    status: str = ""


@query("container.build.mine", permission=TEMPLATE, audiences=MEMBER)
def my_builds(ctx: Context, data: MyBuilds) -> dict[str, Any]:
    """The places you asked to build from templates that need approval, and where each stands."""
    return page_of(ctx, lambda after, limit: store().builds.page(after, limit, status=data.status,
                                                                 person=ctx.actor.id), data,
                   lambda b: shapes.build(b, templates.template_of(b)))


@dataclass
class BuildRef:
    id: UUID


@query("container.build.show_mine", permission=TEMPLATE, audiences=MEMBER)
def my_build(ctx: Context, data: BuildRef) -> dict[str, Any]:
    """One of your builds, with staff's notes: what to change, when it was sent back."""
    b = templates.own(ctx, data.id)
    return shapes.build_detail(b, templates.template_of(b), store().builds.notes(b.id),
                               templates.evidence_shown(ctx, b))


@dataclass
class Resubmit:
    id: UUID
    note: str = ""  # what you changed


@command("container.build.resubmit", permission=TEMPLATE, audiences=MEMBER)
def resubmit_build(ctx: Context, data: Resubmit) -> dict[str, Any]:
    """Send a build that staff sent back for review again, once you changed what they asked."""
    return shapes.build(templates.resubmit(ctx, data.id, data.note))


@command("container.build.withdraw", permission=TEMPLATE, audiences=MEMBER)
def withdraw_build(ctx: Context, data: BuildRef) -> dict[str, Any]:
    """Call off a build that waits for staff or was sent back."""
    return shapes.build(templates.withdraw(ctx, data.id))


OPERATIONS = [create_workspace, mine, show, by_address, search, children, ancestors, descendants, kind_list, join,
              leave, make_request, my_request, withdraw_request, show_invitation, find_invitation, accept_invitation,
              decline_invitation, my_invitations, respond_invitation, template_list, template_show, build,
              my_builds, my_build, resubmit_build, withdraw_build]

