"""Thread's plug-ins for engagement: a message is a target people react to, report, bookmark and are mentioned in;
a thread is a target things are shared to and people report. Something shared to a thread is posted in it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound, on, plugin

from siliconie.engagement.interface.targets import (BOOKMARK, MENTION, REACT, REPORT, SHARE, ReactionRules, Rules,
                                                     TargetType)

from ..application import messages, threads
from ..application.ports import as_uuid, store
from ..domain import entities as e
from ..domain import rules

MESSAGE_RULES = Rules(actions=frozenset({REACT, REPORT, MENTION, BOOKMARK, SHARE}), reactions=ReactionRules())
THREAD_RULES = Rules(actions=frozenset({SHARE, REPORT}))


def _message(target_id: str) -> e.Message | None:
    try:
        return store().messages.get(as_uuid(target_id))
    except ValueError:
        return None


def _access(ctx: Any, thread_id: UUID) -> threads.Access | None:
    try:
        return threads.open_thread(ctx, thread_id)
    except NotFound:
        return None


@plugin("thread_message", default=True)
class Messages(TargetType):
    type = messages.MESSAGE

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        found = _message(target_id)
        return None if found is None or found.deleted else found.container_id

    def can_see(self, ctx: Any, target_id: str) -> bool:
        found = _message(target_id)
        if found is None or found.deleted:
            return False
        a = _access(ctx, found.thread_id)
        return a is not None and (a.me is None or found.seq > a.me.hidden_before)

    def visible(self, ctx: Any, target_ids: list[str]) -> set[str]:
        out: set[str] = set()
        ids = []
        for t in target_ids:
            try:
                ids.append(as_uuid(t))
            except ValueError:
                continue
        found = [m for m in store().messages.many(ids) if not m.deleted]
        allowed: dict[UUID, threads.Access | None] = {}
        for m in found:
            if m.thread_id not in allowed:
                allowed[m.thread_id] = _access(ctx, m.thread_id)
            a = allowed[m.thread_id]
            if a is not None and (a.me is None or m.seq > a.me.hidden_before):
                out.add(str(m.id))
        return out & set(target_ids)

    def rules(self, ctx: Any, target_id: str) -> Rules:
        return MESSAGE_RULES

    def can_moderate(self, ctx: Any, target_id: str) -> bool:
        found = _message(target_id)
        a = _access(ctx, found.thread_id) if found is not None else None
        return a is not None and a.moderator

    def about(self, ctx: Any, target_id: str) -> dict[str, Any]:
        found = _message(target_id)
        if found is None:
            return {}
        words = rules.preview(found)
        return {"title": f"“{words}”" if words else "your message", "link": f"/threads/{found.thread_id}",
                "owner": found.sender_id}


@plugin("thread_thread", default=True)
class Threads(TargetType):
    type = "thread.thread"

    def place(self, ctx: Any, target_id: str) -> UUID | None:
        try:
            found = store().threads.get(as_uuid(target_id))
        except ValueError:
            return None
        return None if found is None else found.container_id

    def can_see(self, ctx: Any, target_id: str) -> bool:
        try:
            return _access(ctx, as_uuid(target_id)) is not None
        except ValueError:
            return False

    def rules(self, ctx: Any, target_id: str) -> Rules:
        return THREAD_RULES

    def can_moderate(self, ctx: Any, target_id: str) -> bool:
        a = _access(ctx, as_uuid(target_id))
        return a is not None and a.moderator

    def about(self, ctx: Any, target_id: str) -> dict[str, Any]:
        found = store().threads.get(as_uuid(target_id))
        return {} if found is None else {"title": found.title or "a conversation", "link": f"/threads/{found.id}",
                                         "owner": found.created_by}


@on("engagement.shared")
def shared(ctx: Context, event: Any) -> None:
    """Engagement checked the person may see both; post what was shared in the thread."""
    if event.destination_type != "thread.thread" or not event.destination_id:
        return
    messages.post_shared(ctx, as_uuid(event.destination_id), event.person, event.target_type, event.target_id,
                         event.note)


LISTENERS = [shared]
