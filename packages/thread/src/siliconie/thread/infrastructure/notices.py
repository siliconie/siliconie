"""Telling people of new messages, through notifications of type ``thread.message`` (so people can mute them):
everyone in the thread but the sender, unless they muted it or only want to hear of mentions (engagement tells
them of those)."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, on
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


@on("thread.message.sent")
def sent(ctx: Context, event: Any) -> None:
    s = store()
    thread = s.threads.get(event.thread)
    if thread is None:
        return
    told = [p.person_id for p in s.participants.of_thread(thread.id)
            if p.active and p.person_id != event.sender and not p.muted and p.notify == e.NOTIFY_ALL]
    if not told:
        return
    who = identity.actor(event.sender) if event.sender else None
    name = who.display_name if who is not None else ""
    if thread.kind == e.DIRECT:
        title = name or _("New message")
    else:
        title = thread.title or _("New message")
    if event.preview:
        body = f"{name}: {event.preview}" if name and thread.kind != e.DIRECT else event.preview
    elif event.attachments:
        body = _("%(name)s sent an attachment.") % {"name": name or _("Someone")}
    elif event.kind == e.STICKER:
        body = _("%(name)s sent a sticker.") % {"name": name or _("Someone")}
    else:
        body = _("New message")
    notifications.notify(ctx, told, "thread.message", title, body=body, link=f"/threads/{thread.id}",
                         container=thread.container_id)


LISTENERS = [sent]
