"""What other packages may call. Everything else in notifications is private to it.

    from siliconie.notifications.interface import api as notifications

    notifications.notify(ctx, [person_id], "form.response.submitted", "A new answer to Customer survey",
                         body="Juma answered it.", link=f"/forms/{form.id}/answers")

Types start with your package's name; people mute notifications by type, or by its start ("form"). Push goes out
by default; email and SMS only when you ask for them in ``channels``. With ``at`` it waits until then.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from uuid import UUID

from siliconie.kernel import Context

from ..application import sending


def notify(ctx: Context, recipients: Sequence[UUID], type: str, title: str, *, body: str = "", link: str = "",
           channels: Iterable[str] | None = None, at: datetime | None = None, app: str = "",
           container: UUID | None = None) -> list[UUID]:
    """Notify people. Answers the new notifications' ids."""
    return [n.id for n in sending.notify(ctx, recipients, type, title, body=body, link=link, channels=channels,
                                         at=at, app=app, container=container)]


def bring_in(items: Iterable[dict]) -> int:
    """Keep notifications another system already sent, such as one being moved from, in people's inboxes as they
    were: nothing is sent again. Each item has ``recipient``, ``container``, ``type``, ``title``, ``body``,
    ``created_at`` and ``read`` (and may have ``link``). Answers how many were kept."""
    return sending.bring_in(items)
