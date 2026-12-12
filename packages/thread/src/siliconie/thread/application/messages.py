"""Messages: sending with attachments, a sticker or a reply, editing, deleting, pinning, forwarding, reading by
number, searching, and notes posted by a subject's package. Attachments are files in storage, kept for
``thread.attachment`` in the thread's place."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound, new_id
from siliconie.kernel.isolation import system_context

from siliconie.engagement.interface import api as engagement
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import announce, as_uuid, licensed, now, refusals, store
from .threads import Access, open_thread, people_of, person_of

MESSAGE = "thread.message"
PAGE_MAX = 100


def _next_seq(thread_id: UUID) -> e.Thread:
    locked = store().threads.locked(thread_id)
    if locked is None:
        raise NotFound(code="thread_not_found")
    locked.last_seq += 1
    return locked


def _post(ctx: Context, thread_id: UUID, kind: str, sender: UUID | None, **values: Any) -> e.Message:
    """Number and keep a message, and move the thread on."""
    thread = _next_seq(thread_id)
    at = now()
    msg = e.Message(id=new_id(), thread_id=thread.id, container_id=thread.container_id, seq=thread.last_seq,
                    kind=kind, sender_id=sender, created_at=at, **values)
    store().messages.add(msg)
    thread.last_message_at = thread.updated_at = at
    store().threads.save(thread)
    if sender is not None:
        me = store().participants.of(thread.id, sender)
        if me is not None and me.active:
            me.last_read_seq = thread.last_seq  # what you send, you have read
            store().participants.save(me)
    announce(thread.id, "thread.message", {"seq": msg.seq})
    return msg


def upload(ctx: Context, thread_id: Any, name: str, content_type: str, size: int, kind: Any = None
           ) -> tuple[dict, dict]:
    """Start uploading an attachment for a thread the person may write in. Each kind (picture, video, voice
    note, document) has its own limits; without ``kind`` it is told from the type."""
    a = open_thread(ctx, thread_id)
    with refusals():
        _may_post(a.thread, a.join())
        kind = rules.attachment_kind(str(content_type or "").split(";", 1)[0].strip().lower(), kind)
    with system_context(a.thread.container_id) as there:
        return storage.start(there, name, content_type, size, purpose=rules.purpose_of(kind),
                             person=person_of(ctx), default=rules.LIMITS[kind])


def limits(ctx: Context, thread_id: Any) -> dict[str, Any]:
    """What each kind of attachment may be in a thread's place, to tell people before they upload."""
    a = open_thread(ctx, thread_id)
    with system_context(a.thread.container_id) as there:
        return {kind: storage.limits(there, rules.purpose_of(kind), default) for kind, default in rules.LIMITS.items()}


def finish(ctx: Context, thread_id: Any, file_id: Any) -> dict[str, Any]:
    a = open_thread(ctx, thread_id)
    with system_context(a.thread.container_id) as there:
        f = storage.file(there, as_uuid(file_id))
        if f is None or rules.kept_for(f["purpose"]) is None or f["created_by"] != person_of(ctx):
            raise NotFound(code="attachment_not_found")
        return storage.finish(there, f["id"])


def _attachments(a: Access, wanted: list[dict[str, Any]]) -> list[tuple[dict[str, Any], tuple, str]]:
    """The uploaded files to attach, checked: the sender's own, ready, kept for threads, in the thread's place, not
    attached before."""
    me = person_of(a.ctx)
    out = []
    ids: list[UUID] = []
    with system_context(a.thread.container_id) as there:
        for item in wanted:
            if not isinstance(item, dict) or not item.get("file"):
                raise Invalid(fields={"attachments": "invalid"})
            try:
                fid = as_uuid(item["file"])
            except ValueError:
                raise Invalid(fields={"attachments": "invalid"}) from None
            f = storage.file(there, fid)
            uploaded_as = rules.kept_for(f["purpose"]) if f is not None else None
            if f is None or uploaded_as is None or f["created_by"] != me:
                raise Invalid(fields={"attachments": "not_found"})
            if f["status"] != "ready":
                raise Invalid(fields={"attachments": "not_ready"})
            with refusals():
                kind = rules.attachment_kind(f["content_type"], item.get("kind") or uploaded_as or None)
            if uploaded_as and kind != uploaded_as:  # sent as another kind than its limits were checked for
                raise Invalid(fields={"attachments": "wrong_kind"})
            with refusals():
                details = rules.media(kind, item.get("duration_ms"), item.get("width"), item.get("height"),
                                      item.get("waveform"))
            ids.append(fid)
            out.append((f, details, kind))
    if len(set(ids)) != len(ids) or store().attachments.used(ids):
        raise Invalid(fields={"attachments": "already_sent"})
    return out


def _mentions(thread: e.Thread, people: list[Any]) -> list[UUID]:
    """Only people in the thread may be mentioned; anyone else is quietly left out."""
    inside = {p.person_id for p in people_of(thread)}
    out = []
    for p in people or []:
        try:
            pid = as_uuid(p)
        except ValueError:
            continue
        if pid in inside and pid not in out:
            out.append(pid)
    return out


def send(ctx: Context, thread_id: Any, body: Any = "", attachments: list[dict[str, Any]] | None = None,
         sticker: Any = None, reply_to: Any = None, mentions: list[Any] | None = None,
         client_id: Any = "") -> e.Message:
    """Send a message: text, attachments (with text or alone), or one sticker; maybe answering another message of
    the thread. Sending again with the same ``client_id`` answers the message already sent."""
    a = open_thread(ctx, thread_id)
    me = a.join()
    with refusals():
        _may_post(a.thread, me)
        cid = rules.text(client_id, "client_id", e.CLIENT_ID_MAX)
    s = store()
    if cid:
        again = s.messages.by_client_id(a.thread.id, me.person_id, cid)
        if again is not None:
            return again
    files = _attachments(a, list(attachments or []))
    with refusals():
        said = rules.message_content(body, len(files), sticker is not None and sticker != "")
    sticker_id = None
    if sticker:
        try:
            sticker_id = as_uuid(sticker)
        except ValueError:
            raise Invalid(fields={"sticker": "not_found"}) from None
        if not engagement.sticker_usable(ctx, sticker_id, a.thread.container_id):
            raise Invalid(fields={"sticker": "not_found"})
    answered = None
    if reply_to:
        answered = _in_thread(a, reply_to, "reply_to")
    named = _mentions(a.thread, list(mentions or []))
    msg = _post(ctx, a.thread.id, e.STICKER if sticker_id else e.TEXT, me.person_id, body=said,
                sticker_id=sticker_id, reply_to=answered.id if answered else None,
                mentions=[str(p) for p in named], client_id=cid)
    for i, (f, (duration, w, h, wave), kind) in enumerate(files):
        s.attachments.add(e.Attachment(id=new_id(), message_id=msg.id, thread_id=msg.thread_id,
                                       container_id=msg.container_id, file_id=f["id"], kind=kind, name=f["name"],
                                       content_type=f["content_type"], size=f["size"], duration_ms=duration,
                                       width=w, height=h, waveform=wave, position=i))
    if named:
        engagement.mention(ctx, MESSAGE, msg.id, named)
    ctx.changed("message")
    ctx.emit(ev.MessageSent(thread=msg.thread_id, message=msg.id, container=msg.container_id, seq=msg.seq,
                            kind=msg.kind, sender=me.person_id, preview=rules.preview(msg),
                            attachments=len(files)))
    return msg


def _in_thread(a: Access, message_id: Any, field: str) -> e.Message:
    try:
        found = store().messages.get(as_uuid(message_id))
    except ValueError:
        found = None
    if found is None or found.thread_id != a.thread.id or (a.me is not None and found.seq <= a.me.hidden_before):
        raise Invalid(fields={field: "not_found"})
    return found


def _message(ctx: Context, message_id: Any) -> tuple[Access, e.Message]:
    try:
        found = store().messages.get(as_uuid(message_id))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="message_not_found")
    try:
        a = open_thread(ctx, found.thread_id)
    except NotFound:
        raise NotFound(code="message_not_found") from None
    if a.me is not None and found.seq <= a.me.hidden_before:
        raise NotFound(code="message_not_found")
    return a, found


def edit(ctx: Context, message_id: Any, body: Any, mentions: list[Any] | None = None) -> e.Message:
    a, msg = _message(ctx, message_id)
    with refusals():
        rules.may_edit(msg, person_of(ctx))
        _may_post(a.thread, a.join())
        has_files = bool(store().attachments.of_messages([msg.id]))
        said = rules.text(body, "body", e.BODY_MAX, required=not has_files)
    if said == msg.body and mentions is None:
        return msg
    msg.body, msg.edited_at = said, now()
    if mentions is not None:
        named = _mentions(a.thread, list(mentions))
        msg.mentions = [str(p) for p in named]
        engagement.mention(ctx, MESSAGE, msg.id, named)
    store().messages.save(msg)
    _moved(a.thread.id)
    ctx.changed("body")
    ctx.emit(ev.MessageEdited(thread=msg.thread_id, message=msg.id, container=msg.container_id,
                              sender=person_of(ctx)))
    return msg


def _moved(thread_id: UUID) -> None:
    thread = store().threads.get(thread_id)
    if thread is not None:
        thread.updated_at = now()
        store().threads.save(thread)
        announce(thread.id, "thread.changed")


def delete(ctx: Context, message_id: Any) -> e.Message:
    """Delete a message for everyone: its sender, or the thread's moderators. Its place in the thread stays, saying
    it was deleted; its text, attachments and reactions go."""
    a, msg = _message(ctx, message_id)
    me = person_of(ctx)
    if msg.deleted:
        return msg
    if not (msg.sender_id == me or (a.moderator and a.thread.kind != e.DIRECT)):
        raise Forbidden(code="not_your_message")
    wipe(msg, me)
    with system_context(msg.container_id) as there:
        drop_files(there, msg)
    engagement.forget(MESSAGE, msg.id)
    _moved(a.thread.id)
    ctx.changed("deleted")
    ctx.emit(ev.MessageDeleted(thread=msg.thread_id, message=msg.id, container=msg.container_id,
                               sender=msg.sender_id, deleted_by=me))
    return msg


def wipe(msg: e.Message, by: UUID | None) -> None:
    msg.body, msg.data, msg.mentions, msg.sticker_id = "", {}, [], None
    msg.deleted_at, msg.deleted_by, msg.pinned_at, msg.pinned_by = now(), by, None, None
    store().messages.save(msg)


def drop_files(ctx: Any, msg: e.Message) -> None:
    s = store()
    files = s.attachments.of_messages([msg.id])
    s.attachments.delete([f.id for f in files])
    still = s.attachments.used([f.file_id for f in files])  # a forwarded copy keeps the file
    for f in files:
        if f.file_id in still:
            continue
        try:
            storage.delete(ctx, f.file_id)
        except NotFound:
            pass


def pin(ctx: Context, message_id: Any, pinned: bool) -> e.Message:
    a, msg = _message(ctx, message_id)
    if not a.moderator:
        raise Forbidden(code="not_a_moderator")
    if msg.deleted or msg.kind == e.SYSTEM:
        raise Conflict(code="cannot_pin")
    msg.pinned_at, msg.pinned_by = (now(), person_of(ctx)) if pinned else (None, None)
    store().messages.save(msg)
    _moved(a.thread.id)
    ctx.changed("pinned")
    return msg


def forward(ctx: Context, message_id: Any, to: Any) -> e.Message:
    """Send a copy of a message to another thread the person writes in. Its attachments are shared, not copied:
    they stay the original's files."""
    a, msg = _message(ctx, message_id)
    if msg.deleted or msg.kind == e.SYSTEM:
        raise Conflict(code="cannot_forward")
    there = open_thread(ctx, to)
    me = there.join()
    with refusals():
        _may_post(there.thread, me)
    if there.thread.container_id != a.thread.container_id:
        raise Conflict(code="other_place")  # a file stays in its place
    s = store()
    copy = _post(ctx, there.thread.id, msg.kind, me.person_id, body=msg.body, sticker_id=msg.sticker_id,
                 data=dict(msg.data), forwarded_from=msg.forwarded_from or msg.id)
    for f in s.attachments.of_messages([msg.id]):
        s.attachments.add(e.Attachment(id=new_id(), message_id=copy.id, thread_id=copy.thread_id,
                                       container_id=copy.container_id, file_id=f.file_id, kind=f.kind,
                                       name=f.name, content_type=f.content_type, size=f.size,
                                       duration_ms=f.duration_ms, width=f.width, height=f.height,
                                       waveform=f.waveform, position=f.position))
    ctx.changed("message")
    ctx.emit(ev.MessageSent(thread=copy.thread_id, message=copy.id, container=copy.container_id, seq=copy.seq,
                            kind=copy.kind, sender=me.person_id, preview=rules.preview(copy)))
    return copy


def page(ctx: Context, thread_id: Any, before: int | None, after: int | None, limit: int) -> tuple[Access, list]:
    """Messages by number, oldest first: the newest before ``before`` (the latest when neither is given), or the
    oldest after ``after``, for catching up."""
    a = open_thread(ctx, thread_id)
    floor = a.me.hidden_before if a.me is not None else 0
    n = max(1, min(int(limit or 50), PAGE_MAX))
    return a, store().messages.page(a.thread.id, before=before, after=after, limit=n, floor=floor)


def pinned(ctx: Context, thread_id: Any) -> list[e.Message]:
    a = open_thread(ctx, thread_id)
    floor = a.me.hidden_before if a.me is not None else 0
    return [m for m in store().messages.pinned(a.thread.id) if m.seq > floor]


def search(ctx: Context, words: Any, thread_id: Any = None, limit: int = 20) -> list[e.Message]:
    """Messages with these words, in one thread or in all of the person's."""
    with refusals():
        said = rules.text(words, "words", 100, required=True)
    if len(said) < 2:
        raise Invalid(fields={"words": "too_short"})
    if thread_id:
        a = open_thread(ctx, thread_id)
        threads = [a.thread.id]
        floors = {a.thread.id: a.me.hidden_before if a.me else 0}
    else:
        mine = [p for p in store().participants.all_of(person_of(ctx)) if p.active]
        threads = [p.thread_id for p in mine]
        floors = {p.thread_id: p.hidden_before for p in mine}
    found = store().messages.search(threads, said, max(1, min(limit, PAGE_MAX)))
    return [m for m in found if m.seq > floors.get(m.thread_id, 0)]


def receipts(ctx: Context, thread_id: Any) -> list[e.Participant]:
    """How far each person in the thread has read, for read receipts."""
    a = open_thread(ctx, thread_id)
    return people_of(a.thread)


def attachment_link(ctx: Context, attachment_id: Any, download: bool = False) -> dict[str, Any]:
    try:
        found = store().attachments.get(as_uuid(attachment_id))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="attachment_not_found")
    try:
        _message(ctx, found.message_id)
    except NotFound:
        raise NotFound(code="attachment_not_found") from None
    with system_context(found.container_id) as there:
        return storage.link(there, found.file_id, download=download)


def post_note(ctx: Context, thread: e.Thread, code: str, text: str, data: dict[str, Any] | None = None) -> e.Message:
    """A note in the thread from the thread itself or its subject's package, such as "Staff sent it back"."""
    msg = _post(ctx, thread.id, e.SYSTEM, None, body=rules.text(text, "body", e.BODY_MAX),
                data={"code": code, **(data or {})})
    ctx.emit(ev.MessageSent(thread=msg.thread_id, message=msg.id, container=msg.container_id, seq=msg.seq,
                            kind=msg.kind, preview=rules.preview(msg)))
    return msg


def post_said(ctx: Context, thread: e.Thread, person: UUID, text: str) -> e.Message:
    """A person's words in a subject's thread, said through the subject's package (the note staff wrote when they
    sent a request back, say). They join the thread if they had not."""
    from .threads import join

    join(ctx, thread, person)
    msg = _post(ctx, thread.id, e.TEXT, person, body=rules.text(text, "body", e.BODY_MAX))
    ctx.emit(ev.MessageSent(thread=msg.thread_id, message=msg.id, container=msg.container_id, seq=msg.seq,
                            kind=msg.kind, sender=person, preview=rules.preview(msg)))
    return msg


def post_shared(ctx: Context, thread_id: UUID, person: UUID, target_type: str, target_id: str,
                note: str) -> e.Message | None:
    """Something shared into the thread through engagement: posted as the person's message pointing at it."""
    thread = store().threads.get(thread_id)
    me = store().participants.of(thread_id, person) if thread is not None else None
    if thread is None or thread.status != e.ACTIVE or (me is None and thread.kind != e.SUBJECT):
        return None
    msg = _post(ctx, thread_id, e.SHARED, person, body=note[: e.BODY_MAX],
                data={"target_type": target_type, "target_id": target_id})
    ctx.emit(ev.MessageSent(thread=msg.thread_id, message=msg.id, container=msg.container_id, seq=msg.seq,
                            kind=msg.kind, sender=person, preview=rules.preview(msg)))
    return msg


def _may_post(thread: e.Thread, me: e.Participant | None) -> None:
    if thread.kind != e.SUBJECT:  # a subject's thread comes with its subject, which its own package licenses
        licensed(thread.container_id)
    rules.may_post(thread, me)
