"""What notifications hold about a person: what was sent to them, their devices and their choices."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, on

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any] | None:
    s = store()
    items = s.notifications.of_person(person)
    found = s.devices.of_person(person)
    prefs = s.preferences.of_person(person)
    if not (items or found or prefs):
        return None
    return {
        "notifications": [{"type": n.type, "title": n.title, "body": n.body, "link": n.link,
                           "released_at": n.released_at, "read_at": n.read_at} for n in items],
        "devices": [{"platform": d.platform, "app": d.app, "name": d.name, "last_seen_at": d.last_seen_at}
                    for d in found],
        "preferences": [{"channel": p.channel, "type": p.type_prefix, "enabled": p.enabled} for p in prefs],
    }


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    return s.notifications.erase_person(person) + s.devices.erase_person(person) + s.preferences.erase_person(person)


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    erase(ctx, event.person)


LISTENERS = [account_closed]
