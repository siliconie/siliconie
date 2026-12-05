"""Sending notifications: compose them, release them to the inbox (now, or when scheduled), then deliver each
channel the sender asked for through its own job, so one failing channel is retried alone.

    from siliconie.notifications.interface import api as notifications
    notifications.notify(ctx, [person_id], "form.response.submitted", "New answer", body="...", link="/forms/1")
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from uuid import UUID

from siliconie.kernel import Address, Context, jobs, new_id
from siliconie.kernel.delivery import send as deliver_message

from siliconie.identity.interface import api as identity

from ..domain import rules
from ..domain.entities import (DEFAULT_CHANNELS, EMAIL, FAILED, MUTED, NO_ADDRESS, NO_DEVICE, NOT_SET_UP, PUSH,
                               QUEUED, SENT, SMS, Notification)
from .events import NotificationReleased
from .ports import NotSetUp, PushMessage, TokenGone, now, push, refusals, store

RELEASE, DELIVER = "notifications.release", "notifications.deliver"
TEMPLATE = "notifications.message"


def notify(ctx: Context, recipients: Sequence[UUID], type_: str, title: str, *, body: str = "", link: str = "",
           channels: Iterable[str] | None = None, at: datetime | None = None, app: str = "",
           container: UUID | None = None) -> list[Notification]:
    """One notification for each recipient. With ``at`` in the future it waits until then."""
    recipients = list(dict.fromkeys(UUID(str(r)) for r in recipients))
    with refusals():
        rules.check_recipients(recipients)
        type_ = rules.check_type(type_)
        title, body, link = rules.check_message(title, body, link)
        wanted = rules.check_channels(DEFAULT_CHANNELS if channels is None else channels)
        app = rules.check_app(app)
    created, sender = now(), (None if ctx.actor.system or ctx.actor.anonymous else ctx.actor.id)
    later = at is not None and at > created
    items = [Notification(id=new_id(), recipient_id=r, container_id=container or ctx.container.id, type=type_,
                          title=title, body=body, link=link, app=app, channels=wanted, sender_id=sender,
                          scheduled_for=at if later else None, created_at=created) for r in recipients]
    store().notifications.add_many(items)
    if later:
        jobs.schedule(RELEASE, {"ids": [str(n.id) for n in items]}, container=items[0].container_id, at=at)
    else:
        release(ctx, items)
    return items


def release(ctx: Context, items: Iterable[Notification]) -> int:
    """Put notifications in their inboxes and send them out the ways they ask for, unless muted."""
    at, count, s = now(), 0, store()
    for n in items:
        if not rules.due(n, at):
            continue
        n.released_at = at
        prefs = s.preferences.of_person(n.recipient_id)
        for channel in n.channels:
            if rules.wanted(prefs, channel, n.type):
                n.delivery[channel] = QUEUED
                jobs.schedule(DELIVER, {"id": str(n.id), "channel": channel}, container=n.container_id)
            else:
                n.delivery[channel] = MUTED
        s.notifications.save(n)
        ctx.changed("inbox", resource=n.recipient_id)
        ctx.emit(NotificationReleased(notification=n.id, recipient=n.recipient_id, type=n.type))
        count += 1
    return count


def release_ids(ctx: Context, ids: Iterable[UUID]) -> int:
    return release(ctx, store().notifications.many(ids))


def deliver(ctx: Context, notification_id: UUID, channel: str) -> str:
    """Send one notification one way. Answers what became of it."""
    s = store()
    n = s.notifications.get(notification_id)
    if n is None or channel not in n.channels:
        return ""
    if channel == PUSH:
        outcome = _push(ctx, n)
    else:
        outcome = _message(ctx, n, channel)
    n.delivery[channel] = outcome
    s.notifications.save(n)
    return outcome


def _message(ctx: Context, n: Notification, channel: str) -> str:
    addresses = identity.verified_emails(n.recipient_id) if channel == EMAIL else identity.verified_phones(
        n.recipient_id) if channel == SMS else []
    if not addresses:
        return NO_ADDRESS
    data = {"title": n.title, "body": n.body, "link": n.link}
    deliver_message(ctx, Address(channel, addresses[0]), TEMPLATE, data)
    return SENT


def _push(ctx: Context, n: Notification) -> str:
    s = store()
    targets = rules.push_targets(s.devices.of_person(n.recipient_id), n.app)
    if not targets:
        return NO_DEVICE
    message = PushMessage(title=n.title, body=n.body[:500],
                          data={"id": str(n.id), "type": n.type, "link": n.link, "container": str(n.container_id)})
    sent, failure = 0, None
    for device in targets:
        try:
            push().send(ctx, device, message)
            sent += 1
        except TokenGone:
            s.devices.forget_token(device.token)
        except NotSetUp:
            return NOT_SET_UP
        except Exception as exc:  # the job retries the whole push
            failure = exc
    if failure is not None and not sent:
        raise failure
    return SENT if sent else FAILED
