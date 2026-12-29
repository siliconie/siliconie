"""Sharing templates and making things from them. A place drafts a template, perhaps captured from something it
has; publishing keeps the draft as a numbered version. Templates shared with everyone appear in the gallery; others
only in the place that made them. Making checks the maker may make that kind of thing in their place."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, allowed, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Hidden, Made, Published
from .ports import as_uuid, kind, now, store


def own(ctx: Context, template_id: Any, *, lock: bool = False) -> e.Template:
    key = as_uuid(template_id, "id")
    t = store().templates.locked(key) if lock else store().templates.get(key)
    if t is None or t.container_id != ctx.container.id:
        raise Refused("unknown_template")
    return t


def offered(ctx: Context, template_id: Any) -> e.Template:
    """A published template this place may use: its own, or one shared with everyone."""
    t = store().templates.get(as_uuid(template_id, "template"))
    if (t is None or t.status != e.PUBLISHED or t.hidden_at is not None
            or (t.visibility != e.EVERYONE and t.container_id != ctx.container.id)):
        raise Refused("unknown_template")
    return t


def _kind(key: Any):
    found = kind(str(key or ""))
    if found is None:
        raise Rejected("kind", "unknown_template_kind")
    return found


def _apply(t: e.Template, given: dict[str, Any]) -> None:
    if "name" in given:
        t.name = rules.text(given["name"], "name", 200, needed=True)
    for k, most in (("summary", 300), ("description", 10000)):
        if k in given:
            setattr(t, k, rules.text(given[k], k, most))
    if given.get("tags") is not None:
        t.tags = rules.tags(given["tags"])
    if given.get("visibility") is not None:
        if given["visibility"] not in e.VISIBILITIES:
            raise Rejected("visibility", "invalid_template_visibility")
        t.visibility = given["visibility"]
    if given.get("payload") is not None:
        t.draft = _kind(t.kind).check(rules.payload(given["payload"]))


def create(ctx: Context, given: dict[str, Any]) -> e.Template:
    found = _kind(given.get("kind"))
    at = now()
    t = e.Template(id=new_id(), container_id=ctx.container.id, kind=found.key, name="", created_by=ctx.actor.id,
                   created_at=at, updated_at=at)
    if given.get("source"):
        given = {**given, "payload": found.capture(ctx, str(given["source"]))}
    _apply(t, given)
    if not t.name:
        raise Rejected("name", "required")
    store().templates.add(t)
    ctx.changed("templates.template", resource=t.id)
    return t


def update(ctx: Context, template_id: Any, given: dict[str, Any]) -> e.Template:
    t = own(ctx, template_id, lock=True)
    _apply(t, given)
    t.updated_at = now()
    store().templates.save(t)
    ctx.changed("templates.template", resource=t.id)
    return t


def publish(ctx: Context, template_id: Any, notes: Any = "") -> e.Version:
    t = own(ctx, template_id, lock=True)
    if not t.draft:
        raise Refused("template_empty")
    payload = _kind(t.kind).check(t.draft)
    latest = store().versions.get(t.id, t.version) if t.version else None
    if latest is not None and latest.payload == payload and t.status == e.PUBLISHED:
        raise Refused("nothing_new")
    v = e.Version(id=new_id(), template_id=t.id, number=t.version + 1, payload=payload,
                  notes=rules.text(notes, "notes", 2000), published_by=ctx.actor.id, published_at=now())
    store().versions.add(v)
    t.version, t.status, t.updated_at = v.number, e.PUBLISHED, now()
    store().templates.save(t)
    ctx.emit(Published(template=t.id, container=t.container_id, number=v.number))
    ctx.changed("templates.template", resource=t.id)
    return v


def withdraw(ctx: Context, template_id: Any) -> e.Template:
    t = own(ctx, template_id, lock=True)
    if t.status != e.PUBLISHED:
        raise Refused("template_not_published")
    t.status, t.updated_at = e.WITHDRAWN, now()
    store().templates.save(t)
    ctx.changed("templates.template", resource=t.id)
    return t


def hide(ctx: Context, template_id: Any, reason: Any) -> e.Template:
    """For the platform's staff: take a template off offer, whoever's it is. New versions of it stay hidden too, and
    the place that made it sees why. What was made from it stays."""
    t = _shared(template_id)
    t.hidden_reason = rules.text(reason, "reason", 500, needed=True)
    t.hidden_at = t.hidden_at or now()
    store().templates.save(t)
    ctx.emit(Hidden(template=t.id, container=t.container_id))
    ctx.changed("templates.template", resource=t.id)
    return t


def unhide(ctx: Context, template_id: Any) -> e.Template:
    t = _shared(template_id)
    if t.hidden_at is None:
        raise Refused("template_not_hidden")
    t.hidden_at, t.hidden_reason = None, ""
    store().templates.save(t)
    ctx.changed("templates.template", resource=t.id)
    return t


def _shared(template_id: Any) -> e.Template:
    """One the platform's staff may decide about: shared with everyone, or hidden before. What a place keeps to
    itself is not theirs to see."""
    t = store().templates.locked(as_uuid(template_id, "id"))
    if t is None or not t.version or (t.visibility != e.EVERYONE and t.hidden_at is None):
        raise Refused("unknown_template")
    return t


def remove(ctx: Context, template_id: Any) -> None:
    t = own(ctx, template_id)
    if t.version:
        raise Refused("template_was_published")  # others may have made things from it; withdraw it instead
    store().templates.remove(t.id)
    ctx.changed("templates.template", resource=t.id)


def copy(ctx: Context, template_id: Any, name: Any = "") -> e.Template:
    """A draft of this place's own, from a template it may use, to change and share again."""
    src = offered(ctx, template_id)
    v = store().versions.get(src.id, src.version)
    at = now()
    t = e.Template(id=new_id(), container_id=ctx.container.id, kind=src.kind,
                   name=rules.text(name or src.name, "name", 200, needed=True), summary=src.summary,
                   description=src.description, tags=list(src.tags), draft=dict(v.payload), copied_from=src.id,
                   created_by=ctx.actor.id, created_at=at, updated_at=at)
    store().templates.add(t)
    ctx.changed("templates.template", resource=t.id)
    return t


def make(ctx: Context, template_id: Any, *, number: Any = None, name: Any = "") -> e.Made:
    t = offered(ctx, template_id)
    found = _kind(t.kind)
    if found.permission and not allowed(ctx, found.permission):
        raise Refused("may_not_make_this_kind")
    which = int(number) if number not in (None, "") else t.version
    v = store().versions.get(t.id, which)
    if v is None:
        raise Rejected("version", "no_such_version")
    made = found.make(ctx, v.payload, rules.text(name, "name", 200) or t.name)
    m = e.Made(id=new_id(), template_id=t.id, number=v.number, container_id=ctx.container.id,
               thing_id=str(made.get("id") or ""), label=str(made.get("label") or "")[:200], by=ctx.actor.id,
               at=now())
    store().made.add(m)
    t = store().templates.locked(t.id)
    t.uses += 1
    store().templates.save(t)
    ctx.emit(Made(template=t.id, container=ctx.container.id, thing=m.thing_id, kind=t.kind))
    ctx.changed("templates.made", resource=m.id)
    return m
