"""What thread's operations answer."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.engagement.interface import api as engagement
from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e
from ..domain import rules


def people(ids: list[UUID | None]) -> dict[UUID, dict[str, Any]]:
    found = identity.actors([i for i in ids if i is not None])
    return {i: {"id": a.id, "name": a.display_name, "handle": a.handle} for i, a in found.items()}


def _person(who: dict[UUID, dict[str, Any]], pid: UUID | None) -> dict[str, Any] | None:
    if pid is None:
        return None
    return who.get(pid) or {"id": pid, "name": "", "handle": None}


def participant(p: e.Participant, who: dict[UUID, dict[str, Any]]) -> dict[str, Any]:
    return {"person": _person(who, p.person_id), "role": p.role, "last_read_seq": p.last_read_seq,
            "joined_at": p.joined_at}


def mine(p: e.Participant | None) -> dict[str, Any] | None:
    if p is None:
        return None
    return {"role": p.role, "last_read_seq": p.last_read_seq, "muted": p.muted, "notify": p.notify}


def thread(t: e.Thread, me: e.Participant | None = None, *, last: e.Message | None = None, unread: int = 0,
           who: dict[UUID, dict[str, Any]] | None = None, others: list[e.Participant] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": t.id, "place": t.container_id, "kind": t.kind, "title": t.title, "description": t.description,
        "subject": {"type": t.subject_type, "id": t.subject_id} if t.kind == e.SUBJECT else None,
        "broadcast": t.broadcast, "status": t.status, "last_seq": t.last_seq, "last_message_at": t.last_message_at,
        "updated_at": t.updated_at, "mine": mine(me), "unread": unread,
    }
    if last is not None:
        who = who if who is not None else people([last.sender_id])
        out["last"] = {"seq": last.seq, "kind": last.kind, "sender": _person(who, last.sender_id),
                       "preview": rules.preview(last), "deleted": last.deleted, "at": last.created_at}
    if others is not None:
        out["with"] = [_person(who or {}, p.person_id) for p in others]
    return out


def listed(rows: list[Any]) -> list[dict[str, Any]]:
    """Threads in a list: each with its last message and, for a direct thread, the other person."""
    s = store()
    direct = [t.id for t, *_ in rows if t.kind == e.DIRECT]
    others: dict[UUID, list[e.Participant]] = {}
    for tid in direct:
        others[tid] = [p for p in s.participants.of_thread(tid) if p.active]
    ids: list[UUID | None] = [last.sender_id for _, _, last, _ in rows if last is not None]
    ids += [p.person_id for ps in others.values() for p in ps]
    who = people(ids)
    out = []
    for t, me, last, unread in rows:
        with_ = None
        if t.kind == e.DIRECT and me is not None:
            with_ = [p for p in others.get(t.id, []) if p.person_id != me.person_id]
        out.append(thread(t, me, last=last, unread=unread, who=who, others=with_))
    return out


def messages(ctx: Any, rows: list[e.Message], *, reactions: bool = True) -> list[dict[str, Any]]:
    """Messages with their attachments, the messages they answer and, with ``reactions``, their reactions and the
    person's own, from engagement."""
    s = store()
    files: dict[UUID, list[e.Attachment]] = {}
    for a in s.attachments.of_messages([r.id for r in rows]):
        files.setdefault(a.message_id, []).append(a)
    quoted = {q.id: q for q in s.messages.many([r.reply_to for r in rows if r.reply_to])}
    who = people([r.sender_id for r in rows] + [q.sender_id for q in quoted.values()])
    stickers = engagement.sticker_links([r.sticker_id for r in rows if r.sticker_id])
    state = {}
    if reactions:
        live = [str(r.id) for r in rows if not r.deleted and r.kind != e.SYSTEM]
        state = engagement.state(ctx, "thread.message", live, ["counts", "mine"]) if live else {}
    out = []
    for r in rows:
        item: dict[str, Any] = {
            "id": r.id, "thread": r.thread_id, "seq": r.seq, "kind": r.kind, "sender": _person(who, r.sender_id),
            "body": "" if r.deleted else r.body, "data": {} if r.deleted else r.data, "mentions": r.mentions,
            "deleted": r.deleted, "edited_at": r.edited_at, "pinned": r.pinned_at is not None,
            "forwarded": r.forwarded_from is not None, "created_at": r.created_at,
            "sticker": {"id": r.sticker_id, "url": stickers.get(r.sticker_id)} if r.sticker_id else None,
            "attachments": [attachment(a) for a in files.get(r.id, [])],
            "reply_to": None,
        }
        if r.reply_to:
            q = quoted.get(r.reply_to)
            item["reply_to"] = {"id": r.reply_to, "seq": q.seq if q else None, "deleted": q is None or q.deleted,
                                "sender": _person(who, q.sender_id) if q else None,
                                "preview": rules.preview(q) if q else ""}
        st = state.get(str(r.id))
        if st is not None:
            item["reactions"] = {"counts": st["counts"]["reactions"], "mine": st["mine"]["reactions"]}
        out.append(item)
    return out


def attachment(a: e.Attachment) -> dict[str, Any]:
    return {"id": a.id, "kind": a.kind, "name": a.name, "content_type": a.content_type, "size": a.size,
            "duration_ms": a.duration_ms, "width": a.width, "height": a.height, "waveform": a.waveform}
