"""Groups, their members, their meetings and attendance."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.errors import Refused, Rejected
from .events import Declined, Joined, Recorded, Requested
from .ports import as_uuid, now, people, store, today


def _text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def _count(value: Any, name: str) -> int | None:
    if value in (None, ""):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise Rejected(name, "invalid") from None
    if not 0 <= n <= 100_000:
        raise Rejected(name, "out_of_range")
    return n


# groups --------------------------------------------------------------------------------------------------------

def group(ctx: Context, key: Any) -> e.Group:
    g = store().groups.get(as_uuid(key, "group") or UUID(int=0))
    if g is None or g.container_id != ctx.container.id:
        raise Refused("no_such_group")
    return g


def _depth(g: e.Group) -> int:
    depth, seen, at = 1, {g.id}, g.parent_id
    while at is not None:
        parent = store().groups.get(at)
        if parent is None or parent.id in seen:
            break
        seen.add(parent.id)
        depth, at = depth + 1, parent.parent_id
    return depth


def set_group(ctx: Context, key: Any, given: dict[str, Any]) -> e.Group:
    if key is None:
        g, new = e.Group(id=new_id(), container_id=ctx.container.id, name="", created_at=now()), True
    else:
        g, new = group(ctx, key), False
    if new or "name" in given:
        g.name = _text(given.get("name"), "name", 120, needed=True)
    for k, limit in (("kind", 40), ("description", 2000), ("meets", 120), ("location", 200)):
        if k in given:
            setattr(g, k, _text(given[k], k, limit))
    if "joining" in given:
        if given["joining"] not in e.JOINING:
            raise Rejected("joining", "invalid_group_joining")
        g.joining = given["joining"]
    if "capacity" in given:
        g.capacity = _count(given["capacity"], "capacity") or None
    if "status" in given:
        if given["status"] not in (e.ACTIVE, e.ARCHIVED):
            raise Rejected("status", "invalid")
        g.status = given["status"]
    if "parent" in given:
        parent = as_uuid(given["parent"], "parent")
        if parent is not None:
            above = group(ctx, parent)
            g.parent_id = above.id
            if above.id == g.id or _depth(g) > e.MOST_DEPTH:
                raise Rejected("parent", "groups_too_deep")
        else:
            g.parent_id = None
    (store().groups.add if new else store().groups.save)(g)
    ctx.changed("groups.group", resource=g.id)
    return g


def active_members(g: e.Group) -> list[e.Member]:
    return store().members.of(g.id, status=e.ACTIVE)


def leaders(g: e.Group) -> list[UUID]:
    return [m.person_id for m in active_members(g) if m.role in (e.LEADER, e.ASSISTANT)]


def leads(ctx: Context, g: e.Group) -> bool:
    return ctx.actor.id in leaders(g)


# members -------------------------------------------------------------------------------------------------------

def _seat(ctx: Context, g: e.Group, person: UUID, role: str, status: str = e.ACTIVE) -> e.Member:
    if role not in e.ROLES:
        raise Rejected("role", "invalid_group_role")
    if status == e.ACTIVE and g.capacity and len(active_members(g)) >= g.capacity:
        raise Refused("group_is_full")
    m = store().members.one(g.id, person)
    if m is not None and m.status == e.ACTIVE:
        raise Refused("in_the_group_already")
    if m is None:
        m = e.Member(id=new_id(), group_id=g.id, container_id=g.container_id, person_id=person)
        store().members.add(m)
    m.role, m.status, m.left_on = role, status, None
    m.joined_on = today(ctx) if status == e.ACTIVE else None
    store().members.save(m)
    if status == e.ACTIVE:
        ctx.emit(Joined(group=g.id, container=g.container_id, person=person, group_name=g.name, role=role))
    ctx.changed("groups.member", resource=g.id)
    return m


def add(ctx: Context, key: Any, person: Any, role: str = e.MEMBER) -> e.Member:
    """Staff, or a group's leaders, add someone of the place."""
    g = group(ctx, key)
    who = as_uuid(person, "person")
    if who is None or not people().in_place(ctx.container.id, who):
        raise Rejected("person", "not_in_this_place")
    if g.status != e.ACTIVE:
        raise Refused("group_archived")
    return _seat(ctx, g, who, role)


def join(ctx: Context, key: Any) -> e.Member:
    """A member of the place joins an open group, or asks to join one by request."""
    g = group(ctx, key)
    if g.status != e.ACTIVE or g.joining == e.CLOSED:
        raise Refused("group_not_open")
    existing = store().members.one(g.id, ctx.actor.id)
    if existing is not None and existing.status == e.REQUESTED:
        raise Refused("asked_to_join_already")
    if g.joining == e.OPEN:
        return _seat(ctx, g, ctx.actor.id, e.MEMBER)
    m = _seat(ctx, g, ctx.actor.id, e.MEMBER, status=e.REQUESTED)
    ctx.emit(Requested(group=g.id, container=g.container_id, person=ctx.actor.id, group_name=g.name,
                       leaders=leaders(g)))
    return m


def answer(ctx: Context, key: Any, person: Any, accept: bool) -> e.Member:
    g = group(ctx, key)
    m = store().members.one(g.id, as_uuid(person, "person") or UUID(int=0))
    if m is None or m.status != e.REQUESTED:
        raise Refused("no_such_join_request")
    if accept:
        return _seat(ctx, g, m.person_id, e.MEMBER)
    m.status = e.DECLINED
    store().members.save(m)
    ctx.emit(Declined(group=g.id, container=g.container_id, person=m.person_id, group_name=g.name))
    ctx.changed("groups.member", resource=g.id)
    return m


def set_role(ctx: Context, key: Any, person: Any, role: str) -> e.Member:
    g = group(ctx, key)
    m = store().members.one(g.id, as_uuid(person, "person") or UUID(int=0))
    if m is None or m.status != e.ACTIVE:
        raise Refused("not_in_the_group")
    if role not in e.ROLES:
        raise Rejected("role", "invalid_group_role")
    m.role = role
    store().members.save(m)
    ctx.changed("groups.member", resource=g.id)
    return m


def remove(ctx: Context, key: Any, person: Any, note: str = "") -> e.Member:
    g = group(ctx, key)
    m = store().members.one(g.id, as_uuid(person, "person") or UUID(int=0))
    if m is None or m.status not in (e.ACTIVE, e.REQUESTED):
        raise Refused("not_in_the_group")
    m.status, m.left_on, m.note = e.LEFT, today(ctx), _text(note, "note", 300)
    store().members.save(m)
    ctx.changed("groups.member", resource=g.id)
    return m


# meetings ------------------------------------------------------------------------------------------------------

def record(ctx: Context, key: Any, given: dict[str, Any]) -> e.Meeting:
    """A meeting: a headcount and who of the members was there. Members not listed count as absent."""
    g = group(ctx, key)
    held_on = given.get("held_on") or today(ctx)
    if held_on > today(ctx):
        raise Rejected("held_on", "met_in_the_future")
    x = e.Meeting(id=new_id(), group_id=g.id, container_id=g.container_id, held_on=held_on,
                  title=_text(given.get("title"), "title", 120), location=_text(given.get("location"), "location", 200),
                  adults=_count(given.get("adults"), "adults"), children=_count(given.get("children"), "children"),
                  visitors=_count(given.get("visitors"), "visitors"), notes=_text(given.get("notes"), "notes", 2000),
                  recorded_by=ctx.actor.id, created_at=now())
    store().meetings.add(x)
    present = mark(ctx, x, given.get("attendance") or {})
    ctx.emit(Recorded(meeting=x.id, group=g.id, container=g.container_id, held_on=str(held_on), present=present))
    ctx.changed("groups.meeting", resource=x.id)
    return x


def mark(ctx: Context, x: e.Meeting, marks: Any) -> int:
    if not isinstance(marks, dict):
        raise Rejected("attendance", "invalid")
    members = {m.person_id for m in store().members.of(x.group_id, status=e.ACTIVE)}
    out = []
    for raw, status in marks.items():
        who = as_uuid(raw, "attendance")
        if who not in members:
            raise Rejected("attendance", "not_a_group_member")
        if status not in e.MARKS:
            raise Rejected("attendance", "invalid_attendance_mark")
        out.append(e.Attendance(id=new_id(), meeting_id=x.id, person_id=who, status=status))
    for who in members - {a.person_id for a in out}:
        out.append(e.Attendance(id=new_id(), meeting_id=x.id, person_id=who, status=e.ABSENT))
    store().attendances.replace(x.id, out)
    return sum(1 for a in out if a.status == e.PRESENT)


def meeting(ctx: Context, key: Any) -> e.Meeting:
    x = store().meetings.get(as_uuid(key, "meeting") or UUID(int=0))
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_meeting")
    return x


def correct(ctx: Context, key: Any, marks: Any) -> e.Meeting:
    x = meeting(ctx, key)
    mark(ctx, x, marks)
    ctx.changed("groups.meeting", resource=x.id)
    return x


def summary(g: e.Group, last: int = 12) -> dict[str, Any]:
    meetings = store().meetings.of(g.id, limit=last)
    marks = store().attendances.of_many([x.id for x in meetings])
    present = sum(1 for a in marks if a.status == e.PRESENT)
    rate = round(100 * present / len(marks)) if marks else None
    heads = [x.adults + (x.children or 0) + (x.visitors or 0) for x in meetings if x.adults is not None]
    return {"members": len(active_members(g)), "meetings": len(meetings), "attendance_rate": rate,
            "average_headcount": round(sum(heads) / len(heads)) if heads else None,
            "last_met": meetings[0].held_on if meetings else None}


def missing(g: e.Group, times: int) -> list[dict[str, Any]]:
    """Members who missed each of the group's last ``times`` meetings they were counted in (not excused)."""
    meetings = store().meetings.of(g.id, limit=max(times, 1))
    if len(meetings) < times:
        return []
    by_person: dict[UUID, list[str]] = {}
    for a in store().attendances.of_many([x.id for x in meetings]):
        by_person.setdefault(a.person_id, []).append(a.status)
    members = {m.person_id: m for m in active_members(g)}
    return [{"person": who, "role": members[who].role, "missed": len(marks)}
            for who, marks in by_person.items()
            if who in members and len(marks) == times and all(s == e.ABSENT for s in marks)]


