"""How notifications' records are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain.entities import Device, Notification, Preference


def notification(n: Notification) -> dict[str, Any]:
    return {"id": n.id, "type": n.type, "title": n.title, "body": n.body, "link": n.link, "app": n.app,
            "container": n.container_id, "sender": n.sender_id, "read": n.read, "read_at": n.read_at,
            "released_at": n.released_at}


def sent(n: Notification) -> dict[str, Any]:
    """For whoever sent it: to whom, when, and what became of each channel."""
    return {"id": n.id, "recipient": n.recipient_id, "type": n.type, "title": n.title,
            "scheduled_for": n.scheduled_for, "released_at": n.released_at, "channels": list(n.channels),
            "delivery": dict(n.delivery)}


def device(d: Device) -> dict[str, Any]:
    return {"id": d.id, "platform": d.platform, "app": d.app, "device_id": d.device_id, "name": d.name,
            "last_seen_at": d.last_seen_at, "created_at": d.created_at}


def preference(p: Preference) -> dict[str, Any]:
    return {"channel": p.channel, "type": p.type_prefix, "enabled": p.enabled, "changed_at": p.changed_at}
