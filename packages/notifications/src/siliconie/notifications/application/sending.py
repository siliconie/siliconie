"""Sending notifications: compose them, release them to the inbox (now, or when scheduled), then deliver each
channel the sender asked for through its own job, so one failing channel is retried alone. Each channel goes
out through the providers routed for it (see ``routing``).

    from siliconie.notifications.interface import api as notifications
    notifications.notify(ctx, [person_id], "form.response.submitted", "New answer", body="...", link="/forms/1")
"""
from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from datetime import datetime
from uuid import UUID

from siliconie.kernel import ConfigurationError, Context, jobs, new_id, push
from siliconie.kernel.delivery import brand_of, layout, render

from siliconie.identity.interface import api as identity

from ..domain import rules
from ..domain.entities import (DEFAULT_CHANNELS, DEVICE, EMAIL, EMAIL_ADDRESS, FAILED, MUTED, NO_ADDRESS, NO_DEVICE,
                               NOT_SET_UP, PHONE, QUEUED, SENT, Notification)
from . import routing
from .events import NotificationReleased
from .ports import AddressGone, NotSetUp, Outgoing, now, refusals, store

RELEASE, DELIVER = "notifications.release", "notifications.deliver"
TEMPLATE = "notifications.message"
SHORT = 640  # the most a short message (SMS, chat) carries


def notify(ctx: Context, recipients: Sequence[UUID], type_: str, title: str, *, body: str = "", link: str = "",
           channels: Iterable[str] | None = None, at: datetime | None = None, app: str = "",
           container: UUID | None = None, sender: UUID | None = None) -> list[Notification]:
    """One notification for each recipient. With ``at`` in the future it waits until then. ``sender`` names who
    sent it when the caller is a background job acting for them."""
    recipients = list(dict.fromkeys(UUID(str(r)) for r in recipients))
    with refusals():
        rules.check_recipients(recipients)
        type_ = rules.check_type(type_)
        title, body, link = rules.check_message(title, body, link)
        wanted = rules.check_channels(DEFAULT_CHANNELS if channels is None else channels)
        app = rules.check_app(app)
    created = now()
    if sender is None and not (ctx.actor.system or ctx.actor.anonymous):
        sender = ctx.actor.id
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
        push([n.recipient_id], "notifications.new", {"notification": str(n.id), "type": n.type,
                                                     "unread": s.notifications.unread(n.recipient_id)})
        count += 1
    return count


def release_ids(ctx: Context, ids: Iterable[UUID]) -> int:
    return release(ctx, store().notifications.many(ids))


def deliver(ctx: Context, notification_id: UUID, channel: str) -> str:
    """Send one notification one way, through the providers routed for that channel here. Answers what became of
    it."""
    s = store()
    n = s.notifications.get(notification_id)
    if n is None or channel not in n.channels:
        return ""
    names = routing.route(ctx, channel)
    if not names:
        outcome = NOT_SET_UP
    elif routing.address_kind(channel, names) == DEVICE:
        outcome = _to_devices(ctx, n, channel, names)
    else:
        outcome = _to_address(ctx, n, channel, names)
    n.delivery[channel] = outcome
    s.notifications.save(n)
    return outcome


def _outgoing(ctx: Context, n: Notification, channel: str) -> Outgoing:
    return _message(ctx, channel, n.title, n.body, n.link,
                    {"id": str(n.id), "type": n.type, "link": n.link, "container": str(n.container_id)})


def _message(ctx: Context, channel: str, title: str, body: str, link: str, data: dict[str, str]) -> Outgoing:
    subject, rendered = render(TEMPLATE, {"title": title, "body": body, "link": link}, ctx.locale)
    text = "\n".join(part for part in (title, body, link) if part)
    # An email in the place's look, with the link as a button
    html = layout(brand_of(ctx), title, body, OPEN.get(ctx.locale.split("-")[0], OPEN["en"]), link) \
        if channel == EMAIL else ""
    return Outgoing(channel=channel, subject=title, body=rendered if channel == EMAIL else body[:500],
                    text=text[:SHORT], link=link, data=data, html=html)


OPEN = {"en": "Open", "sw": "Fungua"}  # an email's button, by language


def to_address(ctx: Context, channel: str, to: str, title: str, *, body: str = "", link: str = "") -> str:
    """Send a message to an address that need not belong to anyone here (an email address or phone number typed
    by hand), through the providers routed for the channel. Nothing goes to an inbox. Answers what became of it.
    A link that is a path in the app is left out: the person may have no account to open it with."""
    names = routing.route(ctx, channel)
    if not names:
        return NOT_SET_UP
    link = link if link.startswith("https://") else ""
    try:
        routing.send(ctx, channel, to, _message(ctx, channel, title, body, link, {"link": link}), names)
    except NotSetUp:
        return NOT_SET_UP
    except AddressGone:
        return FAILED
    return SENT


def _to_address(ctx: Context, n: Notification, channel: str, names: list[str]) -> str:
    kind = routing.address_kind(channel, names)
    addresses = (identity.verified_emails(n.recipient_id) if kind == EMAIL_ADDRESS else
                 identity.verified_phones(n.recipient_id) if kind == PHONE else [])
    if not addresses:
        return NO_ADDRESS
    try:
        handed = routing.send(ctx, channel, addresses[0], _outgoing(ctx, n, channel), names)
    except NotSetUp:
        return NOT_SET_UP
    except AddressGone:
        return FAILED
    routing.record(n.id, channel, handed)
    return SENT


def _to_devices(ctx: Context, n: Notification, channel: str, names: list[str]) -> str:
    s = store()
    targets = rules.push_targets(s.devices.of_person(n.recipient_id), n.app)
    if not targets:
        return NO_DEVICE
    message = _outgoing(ctx, n, channel)
    sent, failure = 0, None
    for device in targets:
        try:
            routing.record(n.id, channel, routing.send(ctx, channel, device.token, message, names))
            sent += 1
        except AddressGone:
            s.devices.forget_token(device.token)
        except NotSetUp:
            return NOT_SET_UP
        except Exception as exc:  # the job retries the whole channel
            failure = exc
    if failure is not None and not sent:
        raise failure
    return SENT if sent else FAILED


def relay(ctx: Context, channel: str, to: str, subject: str, body: str, *, html: str = "") -> str:
    """Send a message the kernel's delivery rendered (a sign-in code, a warning about an account) through the
    providers routed for its channel. Answers the provider that sent it."""
    message = Outgoing(channel=channel, subject=subject, body=body, text=body[:SHORT], sensitive=True, html=html)
    try:
        return routing.send(ctx, channel, to, message).provider
    except NotSetUp:
        raise ConfigurationError(f"no provider is set up to send {channel} here") from None


def addresses_of(person_id: UUID, kind: str) -> list[str]:
    """Where a person can be reached by one kind of address: their app installs, or their proved addresses."""
    if kind == DEVICE:
        return [d.token for d in rules.push_targets(store().devices.of_person(person_id), "")]
    if kind == EMAIL_ADDRESS:
        return identity.verified_emails(person_id)
    if kind == PHONE:
        return identity.verified_phones(person_id)
    return []


def _id_at(when: datetime) -> UUID:
    """A version 7 id for a moment in the past, so inboxes, which go by id, keep old notifications in order."""
    ms = int(when.timestamp() * 1000) & ((1 << 48) - 1)
    rand = int.from_bytes(os.urandom(10), "big")
    value = ms << 80 | 0x7 << 76 | ((rand >> 68) & 0xFFF) << 64 | 0b10 << 62 | rand & ((1 << 62) - 1)
    return UUID(int=value)


def bring_in(items: Iterable[dict]) -> int:
    """Notifications another system sent, kept in inboxes as they were (released, read or not), sent nowhere."""
    made = []
    for item in items:
        at = item["created_at"]
        made.append(Notification(
            id=_id_at(at), recipient_id=item["recipient"], container_id=item["container"],
            type=str(item.get("type") or "imported")[:100], title=str(item.get("title") or "")[:200],
            body=str(item.get("body") or ""), link=str(item.get("link") or "")[:500], channels=[],
            released_at=at, read_at=at if item.get("read") else None, delivery={}, created_at=at))
    if made:
        store().notifications.add_many(made)
    return len(made)
