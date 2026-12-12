"""A person's messages, for the kernel's personal data requests. Erasing them empties and deletes every message
they sent (each keeps its place in its thread, saying it was deleted) and takes them out of every thread."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel.isolation import system_context

from siliconie.engagement.interface import api as engagement

from ..domain import entities as e
from . import messages
from .ports import now, store


def export(ctx: Any, person: UUID) -> dict[str, Any]:
    s = store()
    sent = [m for m in s.messages.all_by(person) if not m.deleted]
    files = {a.message_id: a for a in s.attachments.of_messages([m.id for m in sent])}
    return {
        "messages": [{"thread": m.thread_id, "seq": m.seq, "body": m.body, "at": m.created_at,
                      "attachment": files[m.id].name if m.id in files else None} for m in sent],
        "threads": [{"thread": p.thread_id, "role": p.role, "status": p.status, "joined_at": p.joined_at}
                    for p in s.participants.all_of(person)],
    }


def erase(ctx: Any, person: UUID) -> int:
    s = store()
    gone = 0
    for m in s.messages.all_by(person):
        if not m.deleted:
            messages.wipe(m, None)
            with system_context(m.container_id) as there:
                messages.drop_files(there, m)
            engagement.forget(messages.MESSAGE, m.id)
            gone += 1
    for p in s.participants.all_of(person):
        if p.status == e.ACTIVE:
            p.status, p.left_at = e.LEFT, now()
            s.participants.save(p)
            gone += 1
    return gone
