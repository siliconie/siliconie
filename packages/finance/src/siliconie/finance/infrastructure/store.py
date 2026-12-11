"""The Django store: finance's repositories on its own tables. Records cross into the application as the
domain's dataclasses."""
from __future__ import annotations

from dataclasses import fields
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Sum

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

ZERO = Decimal("0")


def _record(cls, row) -> Any:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})


def _values(item, skip=("id",)) -> dict[str, Any]:
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name not in skip}


class Books:
    def locked(self, container_id: UUID) -> e.Book | None:
        row = m.Book.objects.select_for_update().filter(container_id=container_id).first()
        return None if row is None else _record(e.Book, row)

    def get(self, container_id: UUID) -> e.Book | None:
        row = m.Book.objects.filter(container_id=container_id).first()
        return None if row is None else _record(e.Book, row)

    def add(self, b: e.Book) -> None:
        m.Book.objects.get_or_create(container_id=b.container_id, defaults=_values(b, ("container_id",)))

    def save(self, b: e.Book) -> None:
        m.Book.objects.filter(container_id=b.container_id).update(**_values(b, ("container_id",)))


class Accounts:
    def add(self, a: e.Account) -> None:
        m.Account.objects.create(id=a.id, **_values(a))

    def get(self, account_id: UUID) -> e.Account | None:
        row = m.Account.objects.filter(id=account_id).first()
        return None if row is None else _record(e.Account, row)

    def save(self, a: e.Account) -> None:
        m.Account.objects.filter(id=a.id).update(**_values(a))

    def of_place(self, container_id: UUID) -> list[e.Account]:
        return [_record(e.Account, r) for r in m.Account.objects.filter(container_id=container_id).order_by("code")]

    def by_code(self, container_id: UUID, code: str) -> e.Account | None:
        row = m.Account.objects.filter(container_id=container_id, code=code).first()
        return None if row is None else _record(e.Account, row)

    def by_role(self, container_id: UUID, role: str) -> e.Account | None:
        row = m.Account.objects.filter(container_id=container_id, role=role).order_by("code").first()
        return None if row is None else _record(e.Account, row)


class Entries:
    @staticmethod
    def _entry(row: m.Entry) -> e.Entry:
        lines = [e.Line(account_id=x.account_id, debit=x.debit, credit=x.credit, memo=x.memo, id=x.id)
                 for x in row.lines.all().order_by("id")]
        return e.Entry(lines=lines, **{f.name: getattr(row, f.name) for f in fields(e.Entry) if f.name != "lines"})

    def add(self, entry: e.Entry) -> None:
        row = m.Entry.objects.create(id=entry.id, **_values(entry, ("id", "lines")))
        m.Line.objects.bulk_create([m.Line(entry=row, account_id=x.account_id, debit=x.debit, credit=x.credit,
                                           memo=x.memo) for x in entry.lines])

    def get(self, entry_id: UUID) -> e.Entry | None:
        row = m.Entry.objects.filter(id=entry_id).first()
        return None if row is None else self._entry(row)

    def mark_reversed(self, entry_id: UUID, by: UUID) -> None:
        m.Entry.objects.filter(id=entry_id).update(reversed_by=by)

    def by_source(self, container_id: UUID, source: str, ref: str) -> e.Entry | None:
        row = m.Entry.objects.filter(container_id=container_id, source=source, source_ref=ref).first()
        return None if row is None else self._entry(row)

    def page(self, container_id: UUID, before: str | None, limit: int, *, account_id: UUID | None = None,
             source: str | None = None) -> list[e.Entry]:
        rows = m.Entry.objects.filter(container_id=container_id)
        if account_id is not None:
            rows = rows.filter(lines__account_id=account_id).distinct()
        if source is not None:
            rows = rows.filter(source=source)
        if before:
            rows = rows.filter(id__lt=before)
        return [self._entry(r) for r in rows.order_by("-id")[:limit]]

    def totals(self, container_id: UUID, *, since: date | None = None,
               until: date | None = None) -> dict[UUID, tuple[Decimal, Decimal]]:
        rows = m.Line.objects.filter(entry__container_id=container_id)
        if since is not None:
            rows = rows.filter(entry__date__gte=since)
        if until is not None:
            rows = rows.filter(entry__date__lte=until)
        return {r["account_id"]: (r["d"] or ZERO, r["c"] or ZERO)
                for r in rows.values("account_id").annotate(d=Sum("debit"), c=Sum("credit"))}

    def ledger(self, account_id: UUID, before: int | None, limit: int, *, since: date | None = None,
               until: date | None = None) -> list[dict[str, Any]]:
        rows = m.Line.objects.filter(account_id=account_id).select_related("entry")
        if since is not None:
            rows = rows.filter(entry__date__gte=since)
        if until is not None:
            rows = rows.filter(entry__date__lte=until)
        if before is not None:
            rows = rows.filter(id__lt=before)
        return [{"id": r.id, "entry": r.entry_id, "number": r.entry.number, "date": r.entry.date,
                 "memo": r.memo or r.entry.memo, "debit": r.debit, "credit": r.credit}
                for r in rows.order_by("-id")[:limit]]

    def forget_person(self, person_id: UUID) -> int:
        return (m.Entry.objects.filter(created_by=person_id).update(created_by=None)
                + m.Request.objects.filter(created_by=person_id).update(created_by=None))

    def of_person(self, person_id: UUID) -> list[e.Entry]:
        return [self._entry(r) for r in m.Entry.objects.filter(created_by=person_id).order_by("id")]


class Requests:
    def add(self, r: e.Request) -> None:
        m.Request.objects.create(id=r.id, **_values(r))

    def get(self, request_id: UUID) -> e.Request | None:
        row = m.Request.objects.filter(id=request_id).first()
        return None if row is None else _record(e.Request, row)

    def by_payment(self, payment_id: UUID) -> e.Request | None:
        row = m.Request.objects.filter(payment_id=payment_id).first()
        return None if row is None else _record(e.Request, row)

    def save(self, r: e.Request) -> None:
        m.Request.objects.filter(id=r.id).update(**_values(r))

    def page(self, container_id: UUID, before: str | None, limit: int) -> list[e.Request]:
        rows = m.Request.objects.filter(container_id=container_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_record(e.Request, r) for r in rows.order_by("-id")[:limit]]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.books, self.accounts, self.entries, self.requests = Books(), Accounts(), Entries(), Requests()
