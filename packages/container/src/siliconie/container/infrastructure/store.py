"""The Django store: container's repositories on its own tables. Records cross into the application as the
domain's dataclasses, whose field names are the models' column names."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.utils import timezone

from siliconie.kernel import plugin
from siliconie.kernel.models import SettingValue
from siliconie.kernel.settings import changed as setting_changed

from ..application import directory
from ..application.ports import Store
from ..domain import entities as e
from . import models as m


def tree_changed() -> None:
    directory.changed()
    transaction.on_commit(directory.changed)


class _Repository:
    model: Any
    entity: Any

    def _record(self, row: Any) -> Any:
        values = {}
        for f in fields(self.entity):
            v = getattr(row, f.name)
            values[f.name] = list(v) if isinstance(v, (list, tuple)) else v
        return self.entity(**values)

    def _one(self, rows: Any) -> Any:
        row = rows.first()
        return None if row is None else self._record(row)

    def _all(self, rows: Any) -> list[Any]:
        return [self._record(row) for row in rows]

    @staticmethod
    def _values(record: Any) -> dict[str, Any]:
        return {f.name: getattr(record, f.name) for f in fields(record) if f.name != "id"}

    def add(self, record: Any) -> None:
        self.model.objects.create(id=record.id, **self._values(record))

    def save(self, record: Any) -> None:
        self.model.objects.filter(id=record.id).update(**self._values(record))

    def _page(self, rows: Any, after: str | None, limit: int) -> list[Any]:
        if after:
            rows = rows.filter(id__gt=after)
        return self._all(rows.order_by("id")[:limit])


class Kinds(_Repository):
    model, entity = m.Kind, e.Kind

    def all(self) -> dict[str, e.Kind]:
        return {k.code: k for k in self._all(m.Kind.objects.all())}

    def get(self, code: str) -> e.Kind | None:
        return self._one(m.Kind.objects.filter(code=code))

    def add(self, record: e.Kind) -> None:
        super().add(record)
        tree_changed()

    def save(self, record: e.Kind) -> None:
        super().save(record)
        tree_changed()


class Containers(_Repository):
    model, entity = m.Container, e.Container

    def get(self, container_id: UUID) -> e.Container | None:
        return self._one(m.Container.objects.filter(id=container_id))

    def many(self, ids: Iterable[UUID]) -> list[e.Container]:
        return self._all(m.Container.objects.filter(id__in=list(ids)))

    def _roots(self):
        """Top-level places, the platform's own first, then by when they were made. A place brought over from
        another system may carry an older date than the platform: it never takes the platform's place."""
        platform_first = Case(When(kind="platform", then=Value(0)), default=Value(1), output_field=IntegerField())
        return m.Container.objects.filter(parent_id__isnull=True).order_by(platform_first, "created_at", "id")

    def roots(self) -> list[e.Container]:
        return self._all(self._roots())

    def first_root_id(self) -> UUID | None:
        return self._roots().values_list("id", flat=True).first()

    def by_slug(self, parent_id: UUID | None, slug: str) -> e.Container | None:
        rows = m.Container.objects.filter(slug=slug)
        rows = rows.filter(parent_id=parent_id) if parent_id else rows.filter(parent_id__isnull=True)
        return self._one(rows)

    def children(self, parent_id: UUID, after: str | None, limit: int, *, visibilities: Iterable[str] = (),
                 or_ids: Iterable[UUID] = (), statuses: Iterable[str] = ()) -> list[e.Container]:
        rows = m.Container.objects.filter(parent_id=parent_id)
        visibilities, or_ids, statuses = list(visibilities), list(or_ids), list(statuses)
        if visibilities:
            rows = rows.filter(Q(visibility__in=visibilities) | Q(id__in=or_ids))
        if statuses:
            rows = rows.filter(status__in=statuses)
        return self._page(rows, after, limit)

    def count_children(self, parent_id: UUID) -> int:
        return m.Container.objects.filter(parent_id=parent_id).exclude(status=e.ARCHIVED).count()

    def below(self, path: list[UUID], after: str | None, limit: int) -> list[e.Container]:
        rows = m.Container.objects.filter(path__contains=[path[-1]]).exclude(id=path[-1])
        return self._page(rows, after, limit)

    def height(self, path: list[UUID]) -> int:
        with connection.cursor() as cursor:
            cursor.execute("SELECT max(cardinality(path)) FROM container_container WHERE path @> ARRAY[%s]::uuid[]",
                           [path[-1]])
            deepest = cursor.fetchone()[0] or len(path)
        return deepest - len(path) + 1

    def search(self, after: str | None, limit: int, *, text: str = "", kind: str = "", status: str = "",
               visibilities: Iterable[str] = ()) -> list[e.Container]:
        rows = m.Container.objects.all()
        if text.strip():
            rows = rows.filter(Q(name__icontains=text.strip()) | Q(display_name__icontains=text.strip())
                               | Q(slug__startswith=text.strip().lower()))
        if kind:
            rows = rows.filter(kind=kind)
        if status:
            rows = rows.filter(status=status)
        visibilities = list(visibilities)
        if visibilities:
            rows = rows.filter(visibility__in=visibilities)
        return self._page(rows, after, limit)

    def add(self, record: e.Container) -> bool:
        try:
            with transaction.atomic():
                super().add(record)
        except IntegrityError:
            return False
        tree_changed()
        return True

    def save(self, record: e.Container, *, expected: int | None = None) -> bool:
        values = self._values(record)
        values.pop("version")
        rows = m.Container.objects.filter(id=record.id)
        if expected is not None:
            rows = rows.filter(version=expected)
        try:
            with transaction.atomic():
                done = rows.update(**values, version=F("version") + 1)
        except IntegrityError:
            return False
        if done:
            tree_changed()
        return bool(done)

    def move(self, record: e.Container, new_path: list[UUID]) -> None:
        old = list(record.path)
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE container_container SET path = %s::uuid[] || path[%s:], version = version + 1 "
                "WHERE path @> ARRAY[%s]::uuid[]",
                [new_path, len(old) + 1, record.id])
        m.Container.objects.filter(id=record.id).update(parent_id=new_path[-2], updated_at=timezone.now())
        tree_changed()


class Memberships(_Repository):
    model, entity = m.Membership, e.Membership

    def get(self, container_id: UUID, member_id: UUID) -> e.Membership | None:
        return self._one(m.Membership.objects.filter(container_id=container_id, member_id=member_id))

    def of_container(self, container_id: UUID, after: str | None, limit: int, *,
                     status: str = "") -> list[e.Membership]:
        rows = m.Membership.objects.filter(container_id=container_id)
        return self._page(rows.filter(status=status) if status else rows, after, limit)

    def of_member(self, member_id: UUID, after: str | None, limit: int, *, status: str = "") -> list[e.Membership]:
        rows = m.Membership.objects.filter(member_id=member_id)
        return self._page(rows.filter(status=status) if status else rows, after, limit)

    def member_ids(self, container_id: UUID, limit: int) -> list[UUID]:
        return list(m.Membership.objects.filter(container_id=container_id, status=e.ACTIVE)
                    .order_by("id").values_list("member_id", flat=True)[:limit])

    def any_active(self, member_id: UUID, container_ids: Iterable[UUID]) -> bool:
        return m.Membership.objects.filter(member_id=member_id, container_id__in=list(container_ids),
                                           status=e.ACTIVE).exists()

    def end_all(self, member_id: UUID, at: datetime) -> int:
        return m.Membership.objects.filter(member_id=member_id, status__in=[e.ACTIVE, e.SUSPENDED]).update(
            status=e.LEFT, ended_at=at)


class Invitations(_Repository):
    model, entity = m.Invitation, e.Invitation

    def get(self, invitation_id: UUID) -> e.Invitation | None:
        return self._one(m.Invitation.objects.filter(id=invitation_id))

    def by_digest(self, code_digest: str) -> e.Invitation | None:
        return self._one(m.Invitation.objects.filter(code_digest=code_digest))

    def of_container(self, container_id: UUID, after: str | None, limit: int, *,
                     status: str = "") -> list[e.Invitation]:
        rows = m.Invitation.objects.filter(container_id=container_id)
        return self._page(rows.filter(status=status) if status else rows, after, limit)

    def for_person(self, person_id: UUID, emails: list[str], limit: int) -> list[e.Invitation]:
        from django.db.models import Q

        mine = Q(type="actor", invitee_id=person_id)
        if emails:
            mine |= Q(type="email", email__in=[x.lower() for x in emails])
        return self._all(m.Invitation.objects.filter(mine, status="pending").order_by("-created_at")[:limit])


class JoinRequests(_Repository):
    model, entity = m.JoinRequest, e.JoinRequest

    def get(self, request_id: UUID) -> e.JoinRequest | None:
        return self._one(m.JoinRequest.objects.filter(id=request_id))

    def latest(self, container_id: UUID, person_id: UUID) -> e.JoinRequest | None:
        return self._one(m.JoinRequest.objects.filter(container_id=container_id, person_id=person_id)
                         .order_by("-created_at", "-id"))

    def of_container(self, container_id: UUID, after: str | None, limit: int, *,
                     status: str = "") -> list[e.JoinRequest]:
        rows = m.JoinRequest.objects.filter(container_id=container_id)
        return self._page(rows.filter(status=status) if status else rows, after, limit)

    def withdraw_all(self, person_id: UUID, at: datetime) -> int:
        return m.JoinRequest.objects.filter(person_id=person_id, status=e.PENDING).update(
            status=e.WITHDRAWN, decided_at=at)


class Templates(_Repository):
    model, entity = m.Template, e.Template

    def all(self) -> tuple[dict[UUID, e.Template], dict[UUID, list[e.TemplateChild]]]:
        found = {t.id: t for t in self._all(m.Template.objects.all())}
        children: dict[UUID, list[e.TemplateChild]] = {}
        for row in m.TemplateChild.objects.all():
            children.setdefault(row.template_id, []).append(_child(row))
        return found, children

    def by_code(self, code: str) -> e.Template | None:
        return self._one(m.Template.objects.filter(code=code))

    def add(self, record: e.Template) -> bool:
        try:
            with transaction.atomic():
                super().add(record)
        except IntegrityError:
            return False
        return True

    def add_child(self, child: e.TemplateChild) -> None:
        m.TemplateChild.objects.create(id=child.id, template_id=child.template_id, child_id=child.child_id,
                                       order=child.order, name=child.name)

    def child(self, child_id: UUID) -> e.TemplateChild | None:
        row = m.TemplateChild.objects.filter(id=child_id).first()
        return None if row is None else _child(row)

    def remove_child(self, child_id: UUID) -> None:
        m.TemplateChild.objects.filter(id=child_id).delete()


def _child(row: m.TemplateChild) -> e.TemplateChild:
    return e.TemplateChild(id=row.id, template_id=row.template_id, child_id=row.child_id, order=row.order,
                           name=row.name)


class Builds(_Repository):
    model, entity = m.Build, e.Build

    def get(self, build_id: UUID) -> e.Build | None:
        return self._one(m.Build.objects.filter(id=build_id))

    def page(self, after: str | None, limit: int, *, status: str = "", person: UUID | None = None
             ) -> list[e.Build]:
        rows = m.Build.objects.all()
        if status:
            rows = rows.filter(status=status)
        if person is not None:
            rows = rows.filter(person_id=person)
        return self._page(rows, after, limit)

    def notes(self, build_id: UUID) -> list[e.BuildNote]:
        return [e.BuildNote(id=n.id, build_id=n.build_id, action=n.action, person_id=n.person_id, note=n.note,
                            created_at=n.created_at)
                for n in m.BuildNote.objects.filter(build_id=build_id).order_by("created_at", "id")]

    def add_note(self, note: e.BuildNote) -> None:
        m.BuildNote.objects.create(id=note.id, build_id=note.build_id, action=note.action, person_id=note.person_id,
                                   note=note.note, created_at=note.created_at)


class ContainerSettings:
    def apply(self, container_id: UUID, values: dict[str, Any], by: UUID | None) -> None:
        for key, value in values.items():
            SettingValue.objects.update_or_create(container_id=container_id, key=key,
                                                  defaults={"value": value, "updated_by": by,
                                                            "updated_at": timezone.now()})
            setting_changed(key)


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.kinds = Kinds()
        self.containers = Containers()
        self.memberships = Memberships()
        self.invitations = Invitations()
        self.requests = JoinRequests()
        self.templates = Templates()
        self.builds = Builds()
        self.settings = ContainerSettings()


