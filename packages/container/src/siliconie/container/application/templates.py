"""Templates: blueprints of container trees that platform staff define and people build from."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, KernelError, NotFound, field_text, message_text, new_id, types

from siliconie.identity.interface import api as identity

from ..domain import rules
from ..domain import templates as plans
from ..domain.entities import (ACTIVE, ANYWHERE, APPROVE, ARCHIVED, BUILT, INSIDE, KINDS, NOWHERE, PENDING, REJECT,
                               REJECTED, RESUBMITTED, RETURN, RETURNED, SUBMITTED, WITHDRAW, WITHDRAWN, Build,
                               BuildNote, Container, Template, TemplateChild)
from ..domain.errors import Blocked, Rejected
from . import containers
from .events import BuildReviewed, TemplateBuilt
from .kinds import clean_settings
from .ports import now, refusals, requirement, store


def get(code: str) -> Template:
    found = store().templates.by_code(code)
    if found is None:
        raise NotFound(code="template_not_found")
    return found


def _clean(t: Template) -> None:
    rules.check_code(t.code)
    t.name = rules.check_name(t.name)
    t.description = rules.check_description(t.description)
    t.visibility = rules.check_visibility(t.visibility)
    kind = store().kinds.get(t.kind)
    if kind is None or not kind.active or kind.abstract:
        raise Rejected("kind", "unknown")
    t.settings = clean_settings(t.settings, "settings")
    if not isinstance(t.entitlements, list) or not all(isinstance(e, str) and e for e in t.entitlements):
        raise Rejected("entitlements", "invalid")
    if not isinstance(t.requirements, dict) or not all(isinstance(k, str) and k for k in t.requirements):
        raise Rejected("requirements", "invalid")
    if not isinstance(t.standalone, bool):
        raise Rejected("standalone", "invalid")
    if t.inside not in INSIDE:
        raise Rejected("inside", "invalid")
    if t.inside == KINDS:
        if not isinstance(t.parents, list) or not t.parents:
            raise Rejected("parents", "required")
        known = store().kinds.all()
        if not all(isinstance(c, str) and c in known for c in t.parents):
            raise Rejected("parents", "unknown_kind")
        t.parents = list(dict.fromkeys(t.parents))
    else:
        t.parents = []
    if t.inside == NOWHERE and not t.standalone:
        raise Rejected("inside", "nowhere_to_go")
    if t.status not in (ACTIVE, ARCHIVED):
        raise Rejected("status", "invalid")


def define(ctx: Context, **fields: Any) -> Template:
    """A new template. Where it may be built, when not given, starts from what its kind allows."""
    kind = store().kinds.get(fields.get("kind", ""))
    if fields.get("standalone") is None:
        fields["standalone"] = bool(kind and kind.can_be_root)
    if fields.get("inside") is None:
        fields["inside"] = KINDS if kind and kind.parents else ANYWHERE
    if fields.get("parents") is None:
        fields["parents"] = list(kind.parents) if kind else []
    t = Template(id=new_id(), created_at=now(), **fields)
    with refusals():
        _clean(t)
        if not store().templates.add(t):
            raise Rejected("code", "taken")
    ctx.changed("template", resource=t.id)
    return t


CHANGEABLE = ("name", "kind", "description", "visibility", "settings", "entitlements", "needs_approval",
              "requirements", "standalone", "inside", "parents", "status")


def update(ctx: Context, code: str, changes: dict[str, Any]) -> Template:
    t = get(code)
    changes = {k: v for k, v in changes.items() if k in CHANGEABLE and v is not None}
    for k, v in changes.items():
        setattr(t, k, v)
    with refusals():
        _clean(t)
    t.version += 1
    store().templates.save(t)
    ctx.changed(*changes, resource=t.id)
    return t


def add_child(ctx: Context, code: str, child_code: str, *, order: int = 0, name: str = "") -> TemplateChild:
    parent, child = get(code), get(child_code)
    _all, children = store().templates.all()
    with refusals():
        if plans.contains(child.id, parent.id, children):
            raise Blocked("template_loop", "That would make the template contain itself.")
        plans.check_fit(child, store().kinds.all(), parent.kind)
        name = rules.check_name(name, required=False)
    row = TemplateChild(id=new_id(), template_id=parent.id, child_id=child.id, order=order, name=name)
    store().templates.add_child(row)
    parent.version += 1
    store().templates.save(parent)
    ctx.changed("children", resource=parent.id)
    return row


def remove_child(ctx: Context, code: str, child_id: UUID) -> None:
    parent = get(code)
    row = store().templates.child(child_id)
    if row is None or row.template_id != parent.id:
        raise NotFound(code="template_child_not_found")
    store().templates.remove_child(child_id)
    parent.version += 1
    store().templates.save(parent)
    ctx.changed("children", resource=parent.id)


def listed(include_archived: bool = False) -> list[Template]:
    found, _children = store().templates.all()
    return sorted((t for t in found.values() if include_archived or t.status == ACTIVE), key=lambda t: t.code)


def describe(t: Template, *, options: bool = False) -> dict[str, Any]:
    """A template as people see it. With ``options``, for staff, each requirement's options too, such as which
    application form it asks for."""
    found, children = store().templates.all()
    extra = {"requirement_options": dict(t.requirements)} if options else {}
    return {**extra, "code": t.code, "name": t.name, "kind": t.kind, "description": t.description,
            "visibility": t.visibility, "settings": t.settings, "entitlements": t.entitlements,
            "needs_approval": t.needs_approval, "requirements": sorted(t.requirements), "standalone": t.standalone,
            "inside": t.inside, "parents": t.parents, "status": t.status,
            "version": t.version,
            "children": [{"id": c.id, "template": found[c.child_id].code, "order": c.order, "name": c.name}
                         for c in sorted(children.get(t.id, []), key=lambda c: (c.order, str(c.id)))
                         if c.child_id in found]}


def _plan(t: Template, name: str = "") -> list[plans.Node]:
    found, children = store().templates.all()
    return plans.plan(t, found, children, name=name)


def problems(ctx: Context, t: Template, parent: Container | None) -> list[str]:
    """What would stop this template being built here, as codes. Empty when nothing would."""
    out: list[str] = []
    if t.status != ACTIVE:
        out.append("template_archived")
    try:
        with refusals():
            nodes = _plan(t)
            if any(n.template.status != ACTIVE for n in nodes):
                raise Blocked("template_archived")
            plans.check_plan(nodes, store().kinds.all(), parent.kind if parent else None)
    except KernelError as exc:
        out.append(exc.code if not getattr(exc, "fields", None) else next(iter(exc.fields.values())))
    for key, options in sorted(t.requirements.items()):
        check = requirement(key)
        if check is None:
            out.append("requirement_unchecked")
            continue
        try:
            check.check(ctx, t.code, options, parent.id if parent else None)
        except KernelError as exc:
            out.append(exc.code)
    return list(dict.fromkeys(out))


def reasons(codes: list[str], locale: str | None = None) -> list[dict[str, str]]:
    """What each problem code means, for people."""
    out = []
    for code in codes:
        text = message_text(code, locale)
        out.append({"code": code, "message": field_text(code, locale) if text == code else text})
    return out


def _check(ctx: Context, t: Template, parent: Container | None, *, requirements: bool = True
           ) -> list[plans.Node]:
    if t.status != ACTIVE:
        raise NotFound(code="template_not_found")
    with refusals():
        nodes = _plan(t)
        if any(n.template.status != ACTIVE for n in nodes):
            raise Blocked("template_archived", "Part of this template is archived.")
        plans.check_plan(nodes, store().kinds.all(), parent.kind if parent else None)
    if requirements:
        _requirements(ctx, t, parent)
    return nodes


def _requirements(ctx: Context, t: Template, parent: Container | None) -> dict[str, Any]:
    """Check what the template requires of the caller, and answer what each check keeps as evidence."""
    kept: dict[str, Any] = {}
    for key, options in sorted(t.requirements.items()):
        check = requirement(key)
        if check is None:
            with refusals():
                raise Blocked("requirement_unchecked", "This template needs something nothing here can check.")
        check.check(ctx, t.code, options, parent.id if parent else None)
        found = check.evidence(ctx, t.code, options, ctx.actor.id)
        if found is not None:
            kept[key] = found
    return kept


MAX_NOTE = 2000


def _note(text: str) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) > MAX_NOTE:
        with refusals():
            raise Rejected("note", "too_long")
    return cleaned


def _history(ctx: Context, b: Build, action: str, note: str) -> None:
    store().builds.add_note(BuildNote(id=new_id(), build_id=b.id, action=action, person_id=ctx.actor.id,
                                      note=note, created_at=now()))
    template = template_of(b)
    ctx.emit(BuildReviewed(build=b.id, template=template.code if template else "", person=b.person_id,
                           action=action, status=b.status, container=b.container_id, note=note,
                           by=ctx.actor.id, parent=b.parent_id))


def template_of(b: Build) -> Template | None:
    found, _children = store().templates.all()
    return found.get(b.template_id)


def build(ctx: Context, code: str, *, name: str = "", slug: str = "", parent: Container | None = None,
          note: str = "") -> dict[str, Any]:
    """Build a template's tree for the caller: as a new workspace (no parent), or inside ``parent``. A template
    that needs approval waits for platform staff, with what its requirements kept, such as an application form's
    answer, and the applicant's ``note``."""
    t = get(code)
    note = _note(note)
    nodes = _check(ctx, t, parent, requirements=False)
    kept = _requirements(ctx, t, parent)
    if t.needs_approval:
        b = Build(id=new_id(), template_id=t.id, person_id=ctx.actor.id, name=name, slug=slug,
                  parent_id=parent.id if parent else None, created_at=now(), evidence=kept)
        store().builds.add(b)
        _history(ctx, b, SUBMITTED, note)
        ctx.changed("build", resource=b.id)
        return {"status": PENDING, "build": b.id, "container": None}
    top = _make(ctx, t, nodes, name=name, slug=slug, parent=parent, creator=ctx.actor.id)
    return {"status": BUILT, "build": None, "container": top.id}


def build_for(ctx: Context, code: str, *, owner: UUID | None, name: str = "", slug: str = "") -> Container:
    """Platform staff start a place that stands on its own from a template, for its first owner (or none yet).
    Places are always started from a template, so they get its settings, parts and licences."""
    t = get(code)
    if owner is not None:
        found = identity.actor(owner)
        if found is None or found.kind not in types.kinds("person"):
            with refusals():
                raise Rejected("owner", "unknown")
    nodes = _check(ctx, t, None)
    return _make(ctx, t, nodes, name=name, slug=slug, parent=None, creator=owner)


def _make(ctx: Context, t: Template, nodes: list[plans.Node], *, name: str, slug: str, parent: Container | None,
          creator: UUID) -> Container:
    made: list[Container] = []
    held: list[set[str]] = []  # the packages each made container is licensed for, its own and from above in the plan
    for i, n in enumerate(nodes):
        above = parent if n.parent is None else made[n.parent]
        inherited = held[n.parent] if n.parent is not None else set()
        own = [k for k in n.template.entitlements if k not in inherited]  # a part needs only what is not given above
        held.append(inherited | set(own))
        made.append(containers.create(
            ctx, kind=n.template.kind, name=(name or n.name) if i == 0 else n.name, parent=above,
            slug=slug if i == 0 else "", visibility=n.template.visibility, description=n.template.description,
            creator=creator if i == 0 else None, settings=n.template.settings,
            origin=("template", n.template.code), origin_version=n.template.version,
            entitlements=own, template=n.template.code, placed=True))
    ctx.emit(TemplateBuilt(template=t.code, container=made[0].id, containers=tuple(c.id for c in made),
                           creator=creator))
    return made[0]


DECISIONS = (APPROVE, REJECT, RETURN)


def decide(ctx: Context, build_id: UUID, action: str, note: str = "") -> Build:
    """Platform staff decide a waiting build: approve it (it is built at once, for the person who asked), reject
    it, or send it back for the applicant to change and resubmit. The note is shown to the applicant. What the
    template requires was checked when the applicant asked; it is not checked again for staff."""
    if action not in DECISIONS:
        with refusals():
            raise Rejected("action", "invalid")
    note = _note(note)
    b = store().builds.get(build_id)
    if b is None:
        raise NotFound(code="build_not_found")
    with refusals():
        if b.status != PENDING:
            raise Blocked(f"build_{b.status}", "This build is not waiting for a decision.")
    if action == APPROVE:
        t = template_of(b)
        if t is None:
            raise NotFound(code="template_not_found")
        parent = containers.get(b.parent_id) if b.parent_id else None
        nodes = _check(ctx, t, parent, requirements=False)
        top = _make(ctx, t, nodes, name=b.name, slug=b.slug, parent=parent, creator=b.person_id)
        b.container_id, b.status = top.id, BUILT
    else:
        b.status = REJECTED if action == REJECT else RETURNED
    b.decided_at, b.decided_by, b.note = now(), ctx.actor.id, note
    store().builds.save(b)
    _history(ctx, b, action, note)
    ctx.changed("status", resource=b.id)
    return b


def own(ctx: Context, build_id: UUID) -> Build:
    """One of the caller's builds."""
    b = store().builds.get(build_id)
    if b is None or b.person_id != ctx.actor.id:
        raise NotFound(code="build_not_found")
    return b


def resubmit(ctx: Context, build_id: UUID, note: str = "") -> Build:
    """Send a build that staff sent back for review again, once its applicant changed what was asked, such as
    their answer to the application form. What the template requires is checked again."""
    note = _note(note)
    b = own(ctx, build_id)
    with refusals():
        if b.status != RETURNED:
            raise Blocked(f"build_{b.status}", "Only a build sent back can be sent again.")
    t = template_of(b)
    if t is None or t.status != ACTIVE:
        raise NotFound(code="template_not_found")
    parent = containers.get(b.parent_id) if b.parent_id else None
    _check(ctx, t, parent, requirements=False)
    b.evidence = _requirements(ctx, t, parent)
    b.status = PENDING
    store().builds.save(b)
    _history(ctx, b, RESUBMITTED, note)
    ctx.changed("status", resource=b.id)
    return b


def withdraw(ctx: Context, build_id: UUID) -> Build:
    """Call off a build that waits for staff or was sent back."""
    b = own(ctx, build_id)
    with refusals():
        if b.status not in (PENDING, RETURNED):
            raise Blocked(f"build_{b.status}", "This build was already decided.")
    b.status = WITHDRAWN
    store().builds.save(b)
    _history(ctx, b, WITHDRAW, "")
    ctx.changed("status", resource=b.id)
    return b


def asked(ctx: Context, t: Template) -> dict[str, Any]:
    """What each of the template's requirements asks of the person who builds it, by requirement key."""
    out: dict[str, Any] = {}
    for key, options in sorted(t.requirements.items()):
        check = requirement(key)
        found = check.asks(ctx, options) if check is not None else None
        if found is not None:
            out[key] = found
    return out


def evidence_shown(ctx: Context, b: Build) -> list[dict[str, Any]]:
    """What met each of the template's requirements, as its plug-in shows it to staff."""
    out = []
    for key, kept in sorted(b.evidence.items()):
        check = requirement(key)
        lines = check.show(ctx, kept) if check is not None else []
        out.append({"requirement": key, "lines": lines})
    return out


