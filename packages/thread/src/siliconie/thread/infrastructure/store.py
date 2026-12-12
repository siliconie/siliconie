"""The Django store."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, Q

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name != "id"}


class _Simple:
    model: Any
    entity: Any

    def add(self, item) -> None:
        self.model.objects.create(id=item.id, **_values(item))

    def get(self, item_id: UUID):
        row = self.model.objects.filter(id=item_id).first()
        return None if row is None else _record(self.entity, row)

    def save(self, item) -> None:
        self.model.objects.filter(id=item.id).update(**_values(item))

    def _all(self, rows) -> list:
        return [_record(self.entity, r) for r in rows]


def _mine(person: UUID):
    return m.Participant.objects.filter(person_id=person, status=e.ACTIVE).values("thread_id")


class Threads(_Simple):
    model, entity = m.Thread, e.Thread

    def claim(self, item: e.Thread) -> tuple[e.Thread, bool]:
        try:
            with transaction.atomic():
                self.add(item)
            return item, True
        except IntegrityError:
            found = (self.direct(item.container_id, item.direct_key) if item.direct_key
                     else self.of_subject(item.subject_type, item.subject_id))
            if found is None:
                raise
            return found, False

    def locked(self, thread_id: UUID) -> e.Thread | None:
        row = m.Thread.objects.select_for_update().filter(id=thread_id).first()
        return None if row is None else _record(e.Thread, row)

    def direct(self, container_id: UUID, key: str) -> e.Thread | None:
        row = m.Thread.objects.filter(container_id=container_id, direct_key=key).first()
        return None if row is None else _record(e.Thread, row)

    def of_subject(self, subject_type: str, subject_id: str) -> e.Thread | None:
        row = m.Thread.objects.filter(subject_type=subject_type, subject_id=subject_id).first()
        return None if row is None else _record(e.Thread, row)

    def many(self, ids: list[UUID]) -> list[e.Thread]:
        return self._all(m.Thread.objects.filter(id__in=ids)) if ids else []

    def of_person(self, person: UUID, before: datetime | None, limit: int, *, kind: str = "",
                  archived: bool = False) -> list[e.Thread]:
        rows = m.Thread.objects.filter(id__in=_mine(person), status=e.ARCHIVED if archived else e.ACTIVE)
        if kind:
            rows = rows.filter(kind=kind)
        if before is not None:
            rows = rows.filter(last_message_at__lt=before)
        return self._all(rows.order_by("-last_message_at", "-id")[:limit])

    def changed_for(self, person: UUID, since: datetime, limit: int) -> list[e.Thread]:
        rows = m.Thread.objects.filter(id__in=_mine(person), updated_at__gt=since)
        return self._all(rows.order_by("-updated_at")[:limit])


class Participants(_Simple):
    model, entity = m.Participant, e.Participant

    def of_thread(self, thread_id: UUID) -> list[e.Participant]:
        return self._all(m.Participant.objects.filter(thread_id=thread_id).order_by("joined_at", "id"))

    def of(self, thread_id: UUID, person: UUID) -> e.Participant | None:
        row = m.Participant.objects.filter(thread_id=thread_id, person_id=person).first()
        return None if row is None else _record(e.Participant, row)

    def of_person(self, person: UUID, thread_ids: list[UUID]) -> list[e.Participant]:
        if not thread_ids:
            return []
        return self._all(m.Participant.objects.filter(person_id=person, thread_id__in=thread_ids))

    def all_of(self, person: UUID) -> list[e.Participant]:
        return self._all(m.Participant.objects.filter(person_id=person).order_by("joined_at"))

    def delete(self, ids: list[UUID]) -> None:
        m.Participant.objects.filter(id__in=ids).delete()


class Messages(_Simple):
    model, entity = m.Message, e.Message

    def by_client_id(self, thread_id: UUID, sender: UUID, client_id: str) -> e.Message | None:
        row = m.Message.objects.filter(thread_id=thread_id, sender_id=sender, client_id=client_id).first()
        return None if row is None else _record(e.Message, row)

    def many(self, ids: list[UUID]) -> list[e.Message]:
        return self._all(m.Message.objects.filter(id__in=ids)) if ids else []

    def page(self, thread_id: UUID, *, before: int | None, after: int | None, limit: int,
             floor: int = 0) -> list[e.Message]:
        rows = m.Message.objects.filter(thread_id=thread_id, seq__gt=floor)
        if after is not None:
            return self._all(rows.filter(seq__gt=after).order_by("seq")[:limit])
        if before is not None:
            rows = rows.filter(seq__lt=before)
        return list(reversed(self._all(rows.order_by("-seq")[:limit])))

    def last(self, thread_ids: list[UUID]) -> dict[UUID, e.Message]:
        if not thread_ids:
            return {}
        rows = (m.Message.objects.filter(thread_id__in=thread_ids).order_by("thread_id", "-seq")
                .distinct("thread_id"))
        return {r.thread_id: _record(e.Message, r) for r in rows}

    def pinned(self, thread_id: UUID) -> list[e.Message]:
        rows = m.Message.objects.filter(thread_id=thread_id, pinned_at__isnull=False).order_by("-pinned_at")
        return self._all(rows)

    def search(self, thread_ids: list[UUID], words: str, limit: int) -> list[e.Message]:
        if not thread_ids:
            return []
        rows = m.Message.objects.filter(thread_id__in=thread_ids, deleted_at__isnull=True, body__icontains=words)
        return self._all(rows.order_by("-created_at")[:limit])

    def unread(self, mine: list[e.Participant], person: UUID) -> dict[UUID, int]:
        """Messages after each participation's last read one, not counting the person's own."""
        if not mine:
            return {}
        q = Q(pk__in=[])
        for p in mine:
            q |= Q(thread_id=p.thread_id, seq__gt=max(p.last_read_seq, p.hidden_before))
        rows = (m.Message.objects.filter(q, deleted_at__isnull=True).exclude(sender_id=person)
                .values("thread_id").annotate(n=Count("id")))
        return {r["thread_id"]: r["n"] for r in rows}

    def all_by(self, person: UUID) -> list[e.Message]:
        return self._all(m.Message.objects.filter(sender_id=person).order_by("id"))


class Attachments(_Simple):
    model, entity = m.Attachment, e.Attachment

    def of_messages(self, message_ids: list[UUID]) -> list[e.Attachment]:
        if not message_ids:
            return []
        return self._all(m.Attachment.objects.filter(message_id__in=message_ids).order_by("message_id", "position"))

    def used(self, file_ids: list[UUID]) -> set[UUID]:
        if not file_ids:
            return set()
        return set(m.Attachment.objects.filter(file_id__in=file_ids).values_list("file_id", flat=True))

    def delete(self, ids: list[UUID]) -> None:
        if ids:
            m.Attachment.objects.filter(id__in=ids).delete()


@plugin("django", default=True)
class DjangoStore(Store):
    threads = Threads()
    participants = Participants()
    messages = Messages()
    attachments = Attachments()

