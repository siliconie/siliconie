"""The Django store: notifications' repositories on their own tables. Records cross into the application as the
domain's dataclasses, whose field names are the models' column names."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


class _Repository:
    model: Any
    entity: Any

    def _record(self, row: Any) -> Any:
        values = {}
        for f in fields(self.entity):
            v = getattr(row, f.name)
            values[f.name] = list(v) if isinstance(v, (list, tuple)) else dict(v) if isinstance(v, dict) else v
        return self.entity(**values)

    def _all(self, rows: Any) -> list[Any]:
        return [self._record(row) for row in rows]

    def _one(self, rows: Any) -> Any:
        row = rows.first()
        return None if row is None else self._record(row)

    @staticmethod
    def _values(record: Any) -> dict[str, Any]:
        return {f.name: getattr(record, f.name) for f in fields(record) if f.name != "id"}


class Notifications(_Repository):
    model, entity = m.Notification, e.Notification

    def add_many(self, items: list[e.Notification]) -> None:
        m.Notification.objects.bulk_create([m.Notification(id=n.id, **self._values(n)) for n in items])

    def get(self, notification_id: UUID) -> e.Notification | None:
        return self._one(m.Notification.objects.filter(id=notification_id))

    def many(self, ids: Iterable[UUID]) -> list[e.Notification]:
        return self._all(m.Notification.objects.filter(id__in=list(ids)).order_by("id"))

    def save(self, n: e.Notification) -> None:
        m.Notification.objects.filter(id=n.id).update(**self._values(n))

    def _released(self, person_id: UUID) -> Any:
        return m.Notification.objects.filter(recipient_id=person_id, released_at__isnull=False)

    def inbox(self, person_id: UUID, before: str | None, limit: int, *, unread: bool = False) -> list[e.Notification]:
        rows = self._released(person_id)
        if unread:
            rows = rows.filter(read_at__isnull=True)
        if before:
            rows = rows.filter(id__lt=before)
        return self._all(rows.order_by("-id")[:limit])

    def released_since(self, person_id: UUID, since: datetime, limit: int) -> list[e.Notification]:
        rows = self._released(person_id).filter(released_at__gt=since)
        return self._all(rows.order_by("-released_at", "-id")[:limit])

    def unread(self, person_id: UUID) -> int:
        return self._released(person_id).filter(read_at__isnull=True).count()

    def read_all(self, person_id: UUID, at: datetime) -> int:
        return self._released(person_id).filter(read_at__isnull=True).update(read_at=at)

    def of_person(self, person_id: UUID, limit: int = 10000) -> list[e.Notification]:
        return self._all(m.Notification.objects.filter(recipient_id=person_id).order_by("-id")[:limit])

    def erase_person(self, person_id: UUID) -> int:
        return m.Notification.objects.filter(recipient_id=person_id).delete()[0]


class Devices(_Repository):
    model, entity = m.Device, e.Device

    def put(self, device: e.Device) -> e.Device:
        row, created = m.Device.objects.get_or_create(token=device.token,
                                                      defaults={"id": device.id, **self._values(device)})
        if not created:
            values = self._values(device)
            values.pop("created_at")
            for k, v in values.items():
                setattr(row, k, v)
            row.save()
        return self._record(row)

    def of_person(self, person_id: UUID) -> list[e.Device]:
        return self._all(m.Device.objects.filter(person_id=person_id).order_by("-last_seen_at", "id"))

    def remove(self, person_id: UUID, token: str) -> bool:
        return bool(m.Device.objects.filter(person_id=person_id, token=token).delete()[0])

    def forget_token(self, token: str) -> None:
        m.Device.objects.filter(token=token).delete()

    def erase_person(self, person_id: UUID) -> int:
        return m.Device.objects.filter(person_id=person_id).delete()[0]


class Preferences(_Repository):
    model, entity = m.Preference, e.Preference

    def of_person(self, person_id: UUID) -> list[e.Preference]:
        return self._all(m.Preference.objects.filter(person_id=person_id).order_by("channel", "type_prefix"))

    def put(self, preference: e.Preference) -> e.Preference:
        row, _created = m.Preference.objects.update_or_create(
            person_id=preference.person_id, channel=preference.channel, type_prefix=preference.type_prefix,
            defaults={"enabled": preference.enabled, "changed_at": preference.changed_at},
            create_defaults={"id": preference.id, "enabled": preference.enabled,
                             "changed_at": preference.changed_at})
        return self._record(row)

    def remove(self, person_id: UUID, channel: str, type_prefix: str) -> bool:
        return bool(m.Preference.objects.filter(person_id=person_id, channel=channel,
                                                type_prefix=type_prefix).delete()[0])

    def erase_person(self, person_id: UUID) -> int:
        return m.Preference.objects.filter(person_id=person_id).delete()[0]


class Dispatches(_Repository):
    model, entity = m.Dispatch, e.Dispatch

    def add(self, dispatch: e.Dispatch) -> None:
        m.Dispatch.objects.create(id=dispatch.id, **self._values(dispatch))

    def find(self, provider: str, provider_id: str) -> list[e.Dispatch]:
        if not provider_id:
            return []
        return self._all(m.Dispatch.objects.filter(provider=provider, provider_id=provider_id))

    def of_notification(self, notification_id: UUID, channel: str | None = None) -> list[e.Dispatch]:
        rows = m.Dispatch.objects.filter(notification_id=notification_id)
        if channel is not None:
            rows = rows.filter(channel=channel)
        return self._all(rows.order_by("created_at", "id"))

    def save(self, dispatch: e.Dispatch) -> None:
        m.Dispatch.objects.filter(id=dispatch.id).update(**self._values(dispatch))


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.notifications = Notifications()
        self.devices = Devices()
        self.preferences = Preferences()
        self.dispatches = Dispatches()
