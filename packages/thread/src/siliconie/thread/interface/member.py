"""Threads for people, at the platform's root (``member``): their conversations, direct, group and about a subject,
found by id whatever place they are in."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, command, query

from ..application import messages, threads
from . import shapes

MEMBER = ["member"]
USE = "thread.use"
PERMISSIONS = [USE]
SENDING = (Limit(30, 60, per="actor"), Limit(600, 3600, per="actor"))
STARTING = (Limit(20, 3600, per="actor"),)
QUICK = (Limit(120, 60, per="actor"),)


def _thread(ctx: Context, a: threads.Access) -> dict[str, Any]:
    others = threads.people_of(a.thread)
    who = shapes.people([p.person_id for p in others])
    out = shapes.thread(a.thread, a.me, who=who)
    out["participants"] = [shapes.participant(p, who) for p in others]
    out["can"] = {"manage": a.manager, "moderate": a.moderator,
                  "post": a.thread.status == "active" and (not a.thread.broadcast or (a.me is not None
                                                                                     and a.me.role == "admin"))}
    return out


def _show(ctx: Context, thread_id: Any) -> dict[str, Any]:
    return _thread(ctx, threads.open_thread(ctx, thread_id))


@dataclass
class Direct:
    person: UUID
    place: UUID | None = None  # empty: the platform


@command("thread.direct.open", permission=USE, audiences=MEMBER, limits=STARTING)
def open_direct(ctx: Context, data: Direct) -> dict[str, Any]:
    """Your direct thread with someone, in a place you both belong to; made the first time."""
    return _show(ctx, threads.open_direct(ctx, data.person, data.place).id)


@dataclass
class Here:
    place: UUID
    words: str = ""  # part of a name or handle
    limit: int = 20


@query("thread.people", permission=USE, audiences=MEMBER)
def people_here(ctx: Context, data: Here) -> dict[str, Any]:
    """The people of a place you belong to, to start a conversation or a group with; by name."""
    words = data.words.strip().casefold()
    found = shapes.people(threads.people_here(ctx, data.place))
    items = sorted((p for p in found.values()
                    if not words or words in p["name"].casefold() or words in (p["handle"] or "").casefold()),
                   key=lambda p: p["name"].casefold())
    return {"items": items[:max(1, min(data.limit, 50))]}


@dataclass
class Group:
    title: str
    people: list[UUID] = field(default_factory=list)
    description: str = ""
    place: UUID | None = None
    broadcast: bool = False  # only admins post


@command("thread.group.create", permission=USE, audiences=MEMBER, limits=STARTING)
def create_group(ctx: Context, data: Group) -> dict[str, Any]:
    """Make a group; you are its admin. Everyone in it must belong to the place."""
    return _show(ctx, threads.create_group(ctx, data.title, data.people, data.description, data.place,
                                           data.broadcast).id)


@dataclass
class About:
    subject_type: str
    subject_id: str


@command("thread.subject.open", permission=USE, audiences=MEMBER)
def open_subject(ctx: Context, data: About) -> dict[str, Any]:
    """The thread about something, such as your build request, when you take part in it; made the first time."""
    return _show(ctx, threads.open_subject(ctx, data.subject_type, data.subject_id).id)


@dataclass
class Mine:
    kind: str = ""  # direct, group or subject; empty: all
    archived: bool = False
    before: datetime | None = None  # the last_message_at of the last thread seen
    limit: int = 30


@query("thread.list", permission=USE, audiences=MEMBER)
def listing(ctx: Context, data: Mine) -> dict[str, Any]:
    """Your threads, most recently active first, with their last message and how many you have not read."""
    n = max(1, min(data.limit, 100))
    rows = threads.mine(ctx, data.before, n, data.kind, data.archived)
    items = shapes.listed(rows)
    return {"items": items, "next": items[-1]["last_message_at"] if len(items) >= n else None}


@dataclass
class ThreadId:
    id: UUID


@query("thread.show", permission=USE, audiences=MEMBER)
def show(ctx: Context, data: ThreadId) -> dict[str, Any]:
    """A thread, who is in it, how far each has read, and what you may do."""
    return _show(ctx, data.id)


@dataclass
class Change:
    id: UUID
    title: str | None = None
    description: str | None = None
    broadcast: bool | None = None


@command("thread.update", permission=USE, audiences=MEMBER)
def update(ctx: Context, data: Change) -> dict[str, Any]:
    """Change a group: its admins."""
    return _show(ctx, threads.update(ctx, data.id, data.title, data.description, data.broadcast).id)


@dataclass
class Archive:
    id: UUID
    archived: bool = True


@command("thread.archive", permission=USE, audiences=MEMBER)
def archive(ctx: Context, data: Archive) -> dict[str, Any]:
    """Close a group to new messages, or open it again: its admins."""
    return _show(ctx, threads.archive(ctx, data.id, data.archived).id)


@dataclass
class People:
    id: UUID
    people: list[UUID] = field(default_factory=list)


@command("thread.participant.add", permission=USE, audiences=MEMBER)
def add(ctx: Context, data: People) -> dict[str, Any]:
    threads.add(ctx, data.id, data.people)
    return _show(ctx, data.id)


@dataclass
class Someone:
    id: UUID
    person: UUID


@command("thread.participant.remove", permission=USE, audiences=MEMBER)
def remove(ctx: Context, data: Someone) -> dict[str, Any]:
    threads.remove(ctx, data.id, data.person)
    return _show(ctx, data.id)


@dataclass
class Role:
    id: UUID
    person: UUID
    role: str  # admin, moderator or member


@command("thread.participant.role", permission=USE, audiences=MEMBER)
def role(ctx: Context, data: Role) -> dict[str, Any]:
    threads.set_role(ctx, data.id, data.person, data.role)
    return _show(ctx, data.id)


@command("thread.leave", permission=USE, audiences=MEMBER)
def leave(ctx: Context, data: ThreadId) -> dict[str, Any]:
    """Leave a thread. A group's last admin hands the role on first."""
    threads.leave(ctx, data.id)
    return {"left": True}


@dataclass
class Settle:
    id: UUID
    muted: bool | None = None
    notify: str | None = None  # all, mentions or none


@command("thread.settings", permission=USE, audiences=MEMBER)
def settle(ctx: Context, data: Settle) -> dict[str, Any]:
    """Mute a thread, or choose what to be told of: every message, mentions only, or nothing."""
    return shapes.mine(threads.settle(ctx, data.id, data.muted, data.notify)) or {}


@dataclass
class Read:
    id: UUID
    seq: int | None = None  # empty: everything so far


@command("thread.read", permission=USE, audiences=MEMBER, limits=QUICK)
def read(ctx: Context, data: Read) -> dict[str, Any]:
    return shapes.mine(threads.mark_read(ctx, data.id, data.seq)) or {}


@command("thread.clear", permission=USE, audiences=MEMBER)
def clear(ctx: Context, data: ThreadId) -> dict[str, Any]:
    """Clear the messages so far, for you only."""
    return shapes.mine(threads.clear(ctx, data.id)) or {}


@command("thread.typing", permission=USE, audiences=MEMBER, limits=QUICK)
def typing(ctx: Context, data: ThreadId) -> dict[str, Any]:
    """Say you are typing; the others see it for a few seconds."""
    threads.typing(ctx, data.id)
    return {"ok": True}


@dataclass
class Wait:
    since: datetime | None = None
    timeout: int = 25
    watching: UUID | None = None  # the thread on screen, to hear who is typing there


@query("thread.wait", permission=USE, audiences=MEMBER)
def wait(ctx: Context, data: Wait) -> dict[str, Any]:
    """Wait up to ``timeout`` seconds (25 at most) for your threads to change, and answer as soon as one does: the
    changed threads, and who is typing in the one you watch. Pass the answer's ``now`` as the next ``since``;
    then fetch new messages with ``thread.messages`` and ``after``."""
    out = threads.wait(ctx, data.since, data.timeout, data.watching)
    return {"threads": shapes.listed(out["threads"]), "typing": list(shapes.people(out["typing"]).values()),
            "now": out["now"]}


@dataclass
class Page:
    id: UUID
    before: int | None = None  # a message number: the newest before it
    after: int | None = None  # a message number: the oldest after it, to catch up
    limit: int = 50


@query("thread.messages", permission=USE, audiences=MEMBER)
def page(ctx: Context, data: Page) -> dict[str, Any]:
    """A thread's messages by number, oldest first, with attachments, what they answer and their reactions."""
    a, rows = messages.page(ctx, data.id, data.before, data.after, data.limit)
    return {"items": shapes.messages(ctx, rows), "last_seq": a.thread.last_seq,
            "first_seq": rows[0].seq if rows else None}


@dataclass
class Attach:
    file: UUID
    kind: str = ""  # image, video, voice or document; empty: from the file's type
    duration_ms: int | None = None  # voice and video; needed for a voice note
    width: int | None = None
    height: int | None = None
    waveform: list[int] = field(default_factory=list)  # a voice note's loudness, 0 to 100


@dataclass
class Send:
    id: UUID
    body: str = ""
    attachments: list[Attach] = field(default_factory=list)
    sticker: UUID | None = None
    reply_to: UUID | None = None
    mentions: list[UUID] = field(default_factory=list)
    client_id: str = ""  # your app's id for it: sending again with the same one keeps one message


@command("thread.message.send", permission=USE, audiences=MEMBER, limits=SENDING)
def send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send a message: text, attachments uploaded with ``thread.attachment.upload``, or one sticker."""
    files = [vars(a) if not isinstance(a, dict) else a for a in data.attachments]
    msg = messages.send(ctx, data.id, data.body, files, data.sticker, data.reply_to, data.mentions, data.client_id)
    return shapes.messages(ctx, [msg])[0]


@dataclass
class Edit:
    id: UUID
    body: str
    mentions: list[UUID] | None = None


@command("thread.message.edit", permission=USE, audiences=MEMBER, limits=SENDING)
def edit(ctx: Context, data: Edit) -> dict[str, Any]:
    """Change the text of a message you sent."""
    return shapes.messages(ctx, [messages.edit(ctx, data.id, data.body, data.mentions)])[0]


@dataclass
class MessageId:
    id: UUID


@command("thread.message.delete", permission=USE, audiences=MEMBER)
def delete(ctx: Context, data: MessageId) -> dict[str, Any]:
    """Delete a message for everyone: yours, or anyone's as a group's moderator."""
    return shapes.messages(ctx, [messages.delete(ctx, data.id)], reactions=False)[0]


@dataclass
class Pin:
    id: UUID
    pinned: bool = True


@command("thread.message.pin", permission=USE, audiences=MEMBER)
def pin(ctx: Context, data: Pin) -> dict[str, Any]:
    return shapes.messages(ctx, [messages.pin(ctx, data.id, data.pinned)])[0]


@dataclass
class Forward:
    id: UUID
    to: UUID  # the thread


@command("thread.message.forward", permission=USE, audiences=MEMBER, limits=SENDING)
def forward(ctx: Context, data: Forward) -> dict[str, Any]:
    """Send a copy of a message to another of your threads in the same place."""
    return shapes.messages(ctx, [messages.forward(ctx, data.id, data.to)])[0]


@query("thread.pinned", permission=USE, audiences=MEMBER)
def pinned(ctx: Context, data: ThreadId) -> dict[str, Any]:
    return {"items": shapes.messages(ctx, messages.pinned(ctx, data.id))}


@dataclass
class Search:
    words: str
    id: UUID | None = None  # one thread; empty: all of yours
    limit: int = 20


@query("thread.search", permission=USE, audiences=MEMBER)
def search(ctx: Context, data: Search) -> dict[str, Any]:
    """Messages with these words, newest first."""
    return {"items": shapes.messages(ctx, messages.search(ctx, data.words, data.id, data.limit), reactions=False)}


@query("thread.receipts", permission=USE, audiences=MEMBER)
def receipts(ctx: Context, data: ThreadId) -> dict[str, Any]:
    """How far each person in the thread has read."""
    rows = messages.receipts(ctx, data.id)
    who = shapes.people([p.person_id for p in rows])
    return {"items": [shapes.participant(p, who) for p in rows]}


@dataclass
class Upload:
    id: UUID  # the thread
    name: str
    content_type: str
    size: int
    kind: str | None = None  # image, video, voice or document; told from the type when not given


@command("thread.attachment.upload", permission=USE, audiences=MEMBER, limits=SENDING)
def upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading an attachment. Send its bytes as ``upload`` says, finish it with
    ``thread.attachment.finish``, then send it in a message."""
    f, target = messages.upload(ctx, data.id, data.name, data.content_type, data.size, data.kind)
    return {"file": f, "upload": target}


@dataclass
class Limits:
    id: UUID  # the thread


@query("thread.attachment.limits", permission=USE, audiences=MEMBER)
def attachment_limits(ctx: Context, data: Limits) -> dict[str, Any]:
    """What each kind of attachment (image, video, voice, document) may be in this thread: ``max_bytes`` and the
    ``types`` kept (none: any)."""
    return messages.limits(ctx, data.id)


@dataclass
class Finish:
    id: UUID  # the thread
    file: UUID


@command("thread.attachment.finish", permission=USE, audiences=MEMBER, limits=SENDING)
def finish(ctx: Context, data: Finish) -> dict[str, Any]:
    """Say an attachment's bytes have been sent; storage checks them."""
    return messages.finish(ctx, data.id, data.file)


@dataclass
class Link:
    id: UUID  # the attachment
    download: bool = False


@query("thread.attachment.link", permission=USE, audiences=MEMBER)
def link(ctx: Context, data: Link) -> dict[str, Any]:
    """A link to an attachment's bytes that works for fifteen minutes."""
    return messages.attachment_link(ctx, data.id, data.download)


OPERATIONS = [open_direct, people_here, create_group, open_subject, listing, show, update, archive, add, remove,
              role, leave, settle, read, clear, typing, wait, page, send, edit, delete, pin, forward, pinned, search,
              receipts, upload, attachment_limits, finish, link]
