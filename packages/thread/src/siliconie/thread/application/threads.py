"""Threads and who takes part in them: opening a direct thread, making a group, opening a subject's thread, the
person's own threads, changing a group, its members and their roles, leaving, muting and marking read."""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound, new_id, registry

from siliconie.container.interface import api as containers

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import Subject, announce, as_uuid, licensed, now, refusals, store, subject_of

MAX_WAIT = 25
WAIT_STEP = 1.0
TYPING_FOR = 6


class Access:
    """A thread as the person in ``ctx`` may use it: ``me`` is their participation (None when a subject's thread
    lets them in without one yet)."""

    def __init__(self, ctx: Context, thread: e.Thread, me: e.Participant | None, subject: Subject | None,
                 moderator: bool) -> None:
        self.ctx, self.thread, self.me, self.subject, self.subject_moderator = ctx, thread, me, subject, moderator

    @property
    def manager(self) -> bool:
        return rules.can_manage(self.thread, self.me)

    @property
    def moderator(self) -> bool:
        return rules.can_moderate(self.thread, self.me, self.subject_moderator)

    def join(self) -> e.Participant:
        """Take part, for a subject's thread the person may use but had not joined yet."""
        if self.me is None:
            self.me = _join(self.ctx, self.thread, self.ctx.actor.id, by=None, change="joined")
        return self.me


def person_of(ctx: Context) -> UUID:
    return ctx.actor.id


def open_thread(ctx: Context, thread_id: Any) -> Access:
    """The thread, when the person may use it; otherwise there is no such thread for them."""
    try:
        found = store().threads.get(as_uuid(thread_id))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="thread_not_found")
    me = store().participants.of(found.id, person_of(ctx))
    me = me if me is not None and me.active else None
    if found.kind == e.SUBJECT:
        try:
            subject = subject_of(found.subject_type)
        except NotFound:
            raise NotFound(code="thread_not_found") from None
        if not subject.can_take_part(ctx, found.subject_id):
            raise NotFound(code="thread_not_found")
        return Access(ctx, found, me, subject, bool(subject.can_moderate(ctx, found.subject_id)))
    if me is None:
        raise NotFound(code="thread_not_found")
    return Access(ctx, found, me, None, False)


def _place(ctx: Context, place: Any) -> UUID:
    """Where a person's own thread lives: a place they are a member of, or the platform's root."""
    if place is None or place == "":
        root = containers.root()
        if root is None:
            raise Conflict(code="no_platform")
        return root.id
    pid = as_uuid(place)
    if containers.container_of(pid) is None or not containers.is_member(ctx.actor.id, pid, through_ancestors=True):
        raise NotFound(code="place_not_found")
    licensed(pid)
    return pid


def _may_join(place: UUID, person: UUID) -> bool:
    root = containers.root()
    if root is not None and place == root.id:
        return True
    return containers.is_member(person, place, through_ancestors=True)


def join(ctx: Context, thread: e.Thread, person: UUID) -> e.Participant:
    """Take someone into a thread, as its subject's package says (staff who answer a request, say)."""
    return _join(ctx, thread, person, by=None, change="joined")


def _join(ctx: Context, thread: e.Thread, person: UUID, *, by: UUID | None, change: str,
          role: str = e.MEMBER) -> e.Participant:
    s = store()
    there = s.participants.of(thread.id, person)
    at = now()
    if there is None:
        there = e.Participant(id=new_id(), thread_id=thread.id, container_id=thread.container_id, person_id=person,
                              role=role, joined_at=at, last_read_seq=thread.last_seq)
        s.participants.add(there)
    elif not there.active:
        there.status, there.role, there.joined_at, there.left_at = e.ACTIVE, role, at, None
        there.last_read_seq = thread.last_seq
        s.participants.save(there)
    else:
        return there
    _touch(thread)
    ctx.emit(ev.ParticipantChanged(thread=thread.id, container=thread.container_id, person=person, change=change,
                                   by=by, role=role))
    return there


def _touch(thread: e.Thread, *, also: tuple[UUID, ...] = ()) -> None:
    thread.updated_at = now()
    store().threads.save(thread)
    announce(thread.id, "thread.changed", also=also)


def _new(ctx: Context, place: UUID, kind: str, **values: Any) -> e.Thread:
    thread, _ = _made(ctx, place, kind, **values)
    return thread


def _made(ctx: Context, place: UUID, kind: str, **values: Any) -> tuple[e.Thread, bool]:
    """A new thread; a direct or subject thread someone made at the same moment is answered instead."""
    at = now()
    thread = e.Thread(id=new_id(), container_id=place, kind=kind, created_by=ctx.actor.id if kind != e.SUBJECT
                      else None, created_at=at, updated_at=at, last_message_at=at, **values)
    if kind == e.GROUP:
        store().threads.add(thread)
    else:
        thread, made = store().threads.claim(thread)
        if not made:
            return thread, False
    ctx.emit(ev.ThreadCreated(thread=thread.id, container=place, kind=kind, created_by=thread.created_by,
                              subject_type=thread.subject_type, subject_id=thread.subject_id))
    return thread, True


def open_direct(ctx: Context, other: UUID, place: Any = None) -> e.Thread:
    """The direct thread between the person and another in a place, made the first time."""
    me = person_of(ctx)
    if other == me:
        raise Invalid(fields={"person": "yourself"})
    where = _place(ctx, place)
    if not _may_join(where, other):
        raise Invalid(fields={"person": "not_a_member"})
    key = rules.direct_key(me, other)
    s = store()
    found = s.threads.direct(where, key)
    made = False
    if found is None:
        found, made = _made(ctx, where, e.DIRECT, direct_key=key)
    if made:
        for pid in (me, other):
            s.participants.add(e.Participant(id=new_id(), thread_id=found.id, container_id=where, person_id=pid,
                                             joined_at=now()))
        ctx.changed("thread")
    else:
        mine = s.participants.of(found.id, me)
        if mine is not None and not mine.active:  # someone who left a direct thread comes back to it
            _join(ctx, found, me, by=me, change="joined")
    return found


def create_group(ctx: Context, title: Any, people: list[UUID], description: Any = "", place: Any = None,
                 broadcast: bool = False) -> e.Thread:
    with refusals():
        t = rules.text(title, "title", e.TITLE_MAX, required=True)
        d = rules.text(description, "description", e.DESCRIPTION_MAX)
    where = _place(ctx, place)
    me = person_of(ctx)
    others = list(dict.fromkeys(p for p in people if p != me))
    if len(others) + 1 > max_people(ctx):
        raise Invalid(fields={"people": "too_many"})
    if any(not _may_join(where, p) for p in others):
        raise Invalid(fields={"people": "not_a_member"})
    thread = _new(ctx, where, e.GROUP, title=t, description=d, broadcast=bool(broadcast))
    s = store()
    s.participants.add(e.Participant(id=new_id(), thread_id=thread.id, container_id=where, person_id=me,
                                     role=e.ADMIN, joined_at=now()))
    for pid in others:
        s.participants.add(e.Participant(id=new_id(), thread_id=thread.id, container_id=where, person_id=pid,
                                         joined_at=now()))
    ctx.changed("thread")
    return thread


def max_people(ctx: Context) -> int:
    return int(ctx.settings("thread.max_people") or 256)


def open_subject(ctx: Context, subject_type: Any, subject_id: Any) -> e.Thread:
    """The thread about a subject, made the first time someone who takes part opens it, with the people its
    package names."""
    if not isinstance(subject_type, str) or not subject_type or not str(subject_id or "").strip():
        raise Invalid(fields={"subject_id": "required"})
    sid = str(subject_id).strip()
    subject = subject_of(subject_type)
    place = subject.place(ctx, sid)
    if place is None or not subject.can_take_part(ctx, sid):
        raise NotFound(code="thread_not_found")
    s = store()
    found = s.threads.of_subject(subject_type, sid)
    if found is not None:
        return found
    title = str(subject.title(ctx, sid) or "")[: e.TITLE_MAX]
    thread, made = _made(ctx, as_uuid(place), e.SUBJECT, subject_type=subject_type, subject_id=sid, title=title)
    if not made:
        return thread
    asker = [] if ctx.actor.system else [person_of(ctx)]
    for pid in dict.fromkeys(list(subject.people(ctx, sid)) + asker):
        s.participants.add(e.Participant(id=new_id(), thread_id=thread.id, container_id=thread.container_id,
                                         person_id=as_uuid(pid), joined_at=now()))
    ctx.changed("thread")
    return thread


def subject_thread(subject_type: str, subject_id: Any) -> e.Thread | None:
    return store().threads.of_subject(subject_type, str(subject_id))


def mine(ctx: Context, before: datetime | None, limit: int, kind: str = "", archived: bool = False) -> list[Any]:
    """The person's threads, most recently active first, each with their participation, its last message and how
    many are unread."""
    me = person_of(ctx)
    s = store()
    threads = s.threads.of_person(me, before, limit, kind=kind, archived=archived)
    return _listed(threads, me)


def _listed(threads: list[e.Thread], me: UUID) -> list[Any]:
    s = store()
    ids = [t.id for t in threads]
    parts = {p.thread_id: p for p in s.participants.of_person(me, ids)}
    last = s.messages.last(ids)
    unread = s.messages.unread(list(parts.values()), me)
    return [(t, parts.get(t.id), last.get(t.id), unread.get(t.id, 0)) for t in threads]


def people_of(thread: e.Thread) -> list[e.Participant]:
    return [p for p in store().participants.of_thread(thread.id) if p.active]


def update(ctx: Context, thread_id: Any, title: Any = None, description: Any = None,
           broadcast: Any = None) -> e.Thread:
    a = open_thread(ctx, thread_id)
    if not a.manager:
        raise Forbidden(code="not_an_admin")
    with refusals():
        if title is not None:
            a.thread.title = rules.text(title, "title", e.TITLE_MAX, required=True)
        if description is not None:
            a.thread.description = rules.text(description, "description", e.DESCRIPTION_MAX)
    if broadcast is not None:
        a.thread.broadcast = bool(broadcast)
    _touch(a.thread)
    ctx.changed("thread")
    return a.thread


def archive(ctx: Context, thread_id: Any, archived: bool) -> e.Thread:
    """Close a group to new messages, or open it again: its admins."""
    a = open_thread(ctx, thread_id)
    if not a.manager:
        raise Forbidden(code="not_an_admin")
    a.thread.status = e.ARCHIVED if archived else e.ACTIVE
    _touch(a.thread)
    ctx.changed("status")
    return a.thread


def add(ctx: Context, thread_id: Any, people: list[UUID]) -> list[e.Participant]:
    a = open_thread(ctx, thread_id)
    if not a.manager:
        raise Forbidden(code="not_an_admin")
    there = people_of(a.thread)
    have = {p.person_id for p in there}
    new = [p for p in dict.fromkeys(people) if p not in have]
    if len(there) + len(new) > max_people(ctx):
        raise Invalid(fields={"people": "too_many"})
    if any(not _may_join(a.thread.container_id, p) for p in new):
        raise Invalid(fields={"people": "not_a_member"})
    out = [_join(ctx, a.thread, p, by=person_of(ctx), change="added") for p in new]
    ctx.changed("participants")
    return out


def _leave(ctx: Context, a: Access, who: e.Participant, status: str, change: str) -> None:
    there = people_of(a.thread)
    if who.role == e.ADMIN and a.thread.kind == e.GROUP and rules.admins(there, excluding=who.person_id) == 0 \
            and len(there) > 1:
        raise Conflict(code="last_admin")
    who.status, who.left_at = status, now()
    store().participants.save(who)
    _touch(a.thread, also=(who.person_id,))  # the one who left or was removed hears it too
    ctx.emit(ev.ParticipantChanged(thread=a.thread.id, container=a.thread.container_id, person=who.person_id,
                                   change=change, by=person_of(ctx)))


def remove(ctx: Context, thread_id: Any, person: UUID) -> None:
    a = open_thread(ctx, thread_id)
    if not a.manager:
        raise Forbidden(code="not_an_admin")
    who = store().participants.of(a.thread.id, person)
    if who is None or not who.active:
        raise NotFound(code="participant_not_found")
    if who.person_id == person_of(ctx):
        raise Invalid(fields={"person": "yourself"})
    _leave(ctx, a, who, e.REMOVED, "removed")
    ctx.changed("participants")


def leave(ctx: Context, thread_id: Any) -> None:
    a = open_thread(ctx, thread_id)
    if a.me is None:
        raise NotFound(code="participant_not_found")
    _leave(ctx, a, a.me, e.LEFT, "left")
    ctx.changed("participants")


def set_role(ctx: Context, thread_id: Any, person: UUID, role: Any) -> e.Participant:
    a = open_thread(ctx, thread_id)
    if not a.manager:
        raise Forbidden(code="not_an_admin")
    if role not in e.ROLES:
        raise Invalid(fields={"role": "invalid"})
    who = store().participants.of(a.thread.id, person)
    if who is None or not who.active:
        raise NotFound(code="participant_not_found")
    if who.role == e.ADMIN and role != e.ADMIN and rules.admins(people_of(a.thread), excluding=person) == 0:
        raise Conflict(code="last_admin")
    who.role = str(role)
    store().participants.save(who)
    _touch(a.thread)
    ctx.emit(ev.ParticipantChanged(thread=a.thread.id, container=a.thread.container_id, person=person,
                                   change="role", by=person_of(ctx), role=who.role))
    ctx.changed("role")
    return who


def settle(ctx: Context, thread_id: Any, muted: Any = None, notify: Any = None) -> e.Participant:
    """The person's own choices for a thread: mute it, and what to be told of."""
    a = open_thread(ctx, thread_id)
    me = a.join()
    if muted is not None:
        me.muted = bool(muted)
    if notify is not None:
        if notify not in e.NOTIFY:
            raise Invalid(fields={"notify": "invalid"})
        me.notify = str(notify)
    store().participants.save(me)
    ctx.changed("settings")
    return me


def mark_read(ctx: Context, thread_id: Any, seq: Any = None) -> e.Participant:
    """Mark read up to a message number (the latest when not given). Marking never goes backwards."""
    a = open_thread(ctx, thread_id)
    me = a.join()
    upto = a.thread.last_seq if seq is None else seq
    if isinstance(upto, bool) or not isinstance(upto, int) or upto < 0:
        raise Invalid(fields={"seq": "invalid"})
    upto = min(upto, a.thread.last_seq)
    if upto > me.last_read_seq:
        me.last_read_seq = upto
        store().participants.save(me)
        _touch(a.thread)  # others' apps show read receipts
    return me


def clear(ctx: Context, thread_id: Any) -> e.Participant:
    """Clear the thread's messages for the person only: they no longer see those so far."""
    a = open_thread(ctx, thread_id)
    me = a.join()
    me.hidden_before = a.thread.last_seq
    me.last_read_seq = a.thread.last_seq
    store().participants.save(me)
    ctx.changed("cleared")
    return me


def typing(ctx: Context, thread_id: Any) -> None:
    """Say the person is typing; it shows for a few seconds."""
    a = open_thread(ctx, thread_id)
    cache = registry.one("kernel.cache")
    key = f"thread:typing:{a.thread.id}"
    who = {k: v for k, v in (cache.get(key) or {}).items() if v > time.time()}
    who[str(person_of(ctx))] = time.time() + TYPING_FOR
    cache.set(key, who, TYPING_FOR)
    announce(a.thread.id, "thread.typing", {"person": str(person_of(ctx))}, but=person_of(ctx))


def typing_now(thread_id: UUID, me: UUID) -> list[UUID]:
    found = registry.one("kernel.cache").get(f"thread:typing:{thread_id}") or {}
    return [UUID(k) for k, until in found.items() if until > time.time() and k != str(me)]


def wait(ctx: Context, since: datetime | None, timeout: int, watching: Any = None) -> dict[str, Any]:
    """Threads of the person's that changed after ``since``, waiting up to ``timeout`` seconds for one to. With
    ``watching`` (the thread on screen), who is typing there. Pass the answer's ``now`` as the next ``since``."""
    me = person_of(ctx)
    watched = open_thread(ctx, watching).thread.id if watching else None
    timeout = max(0, min(int(timeout or 0), MAX_WAIT))
    started = now()
    since = since or started
    deadline = time.monotonic() + timeout
    while True:
        found = store().threads.changed_for(me, since, 50)
        typing_there = typing_now(watched, me) if watched else []
        if found or typing_there or time.monotonic() >= deadline:
            break
        time.sleep(WAIT_STEP)
    latest = max((t.updated_at for t in found if t.updated_at), default=None)
    return {"threads": _listed(found, me), "typing": typing_there,
            "now": max(latest, started) if latest else started - timedelta(seconds=0)}


def people_here(ctx: Context, place: Any) -> list[UUID]:
    """Everyone else in a place the person belongs to: who they may start a conversation with there. Not at the
    platform's root, where everyone belongs."""
    root = containers.root()
    if place is None or place == "" or (root is not None and as_uuid(place) == root.id):
        raise Invalid(fields={"place": "required"})
    where = _place(ctx, place)
    return [p for p in containers.member_ids(where) if p != ctx.actor.id]
