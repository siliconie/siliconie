"""The Django store: payments' repository on its own table. Records cross into the application as the domain's
dataclasses, whose field names are the model's column names."""
from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from ..domain import fees as f
from ..domain import ledger as g
from ..domain.rules import mask
from . import models as m
from . import saved

WAITING = (e.PENDING, e.SENT, e.EXPIRED)  # refunds that may still give money back


class Payments:
    @staticmethod
    def _record(row: m.Payment) -> e.Payment:
        return e.Payment(**{f.name: getattr(row, f.name) for f in fields(e.Payment)})

    @staticmethod
    def _values(p: e.Payment) -> dict[str, Any]:
        return {x.name: getattr(p, x.name) for x in fields(p) if x.name != "id"}

    def add(self, p: e.Payment) -> None:
        m.Payment.objects.create(id=p.id, **self._values(p))

    def get(self, payment_id: UUID) -> e.Payment | None:
        row = m.Payment.objects.filter(id=payment_id).first()
        return None if row is None else self._record(row)

    def locked(self, payment_id: UUID) -> e.Payment | None:
        row = m.Payment.objects.select_for_update().filter(id=payment_id).first()
        return None if row is None else self._record(row)

    def save(self, p: e.Payment) -> None:
        m.Payment.objects.filter(id=p.id).update(**self._values(p))

    def by_provider_ref(self, provider: str, ref: str) -> list[e.Payment]:
        rows = m.Payment.objects.filter(provider=provider, provider_ref=ref).order_by("id")
        return [self._record(r) for r in rows[:10]]

    # Staff search and insights -----------------------------------------------------------------------------------

    SORTS = {"created": "created_at", "amount": "amount", "name": "account_name", "status": "status"}

    @staticmethod
    def _filtered(f: dict[str, Any]):
        rows = m.Payment.objects.all()
        if f.get("test") is not None:
            rows = rows.filter(test=f["test"])
        for name in ("kind", "status", "provider", "method", "network", "currency"):
            if f.get(name):
                rows = rows.filter(**{name: f[name]})
        if f.get("places") is not None:
            rows = rows.filter(container_id__in=f["places"])
        if f.get("purposes"):
            q = Q()
            for prefix in f["purposes"]:
                q |= Q(purpose=prefix) | Q(purpose__startswith=f"{prefix}.")
            rows = rows.filter(q)
        if f.get("since"):
            rows = rows.filter(created_at__gte=f["since"])
        if f.get("until"):
            rows = rows.filter(created_at__lt=f["until"])
        if f.get("least") is not None:
            rows = rows.filter(amount__gte=f["least"])
        if f.get("most") is not None:
            rows = rows.filter(amount__lte=f["most"])
        text = (f.get("text") or "").strip()
        if text:
            q = (Q(account_name__icontains=text) | Q(account__startswith=text) | Q(reference__iexact=text)
                 | Q(provider_ref__iexact=text) | Q(description__icontains=text))
            for phone in f.get("phones") or ():
                q |= Q(account=phone)
            if f.get("text_places"):
                q |= Q(container_id__in=f["text_places"])
            if f.get("text_people"):
                q |= Q(person__in=f["text_people"]) | Q(created_by__in=f["text_people"])
            if f.get("text_id"):
                q |= Q(id=f["text_id"])
            rows = rows.filter(q)
        return rows

    def search(self, f: dict[str, Any], sort: str, descending: bool, offset: int,
               limit: int) -> tuple[list[e.Payment], int]:
        rows = self._filtered(f)
        column = self.SORTS.get(sort, "created_at")
        order = [f"-{column}" if descending else column, "-id" if descending else "id"]
        found = [self._record(r) for r in rows.order_by(*order)[offset:offset + limit]]
        return found, rows.count()

    def insights(self, f: dict[str, Any], top: int) -> dict[str, Any]:
        rows = self._filtered(f)
        ok = rows.filter(status=e.SUCCEEDED)

        def grouped(source, *keys):
            return [dict(g) for g in source.values(*keys).annotate(count=Count("id"), amount=Sum("amount"),
                                                                   fees=Sum("fee")).order_by(*keys)]

        by_status = grouped(rows, "status", "currency")
        return {
            "by_status": by_status,
            "by_purpose": grouped(ok, "purpose", "kind", "currency"),
            "by_method": grouped(ok, "method", "network", "currency"),
            "by_provider": grouped(ok, "provider", "currency"),
            "by_day": [dict(g) for g in ok.annotate(day=TruncDate("created_at")).values("day", "kind", "currency")
                       .annotate(count=Count("id"), amount=Sum("amount")).order_by("day")],
            "top_places": [dict(g) for g in ok.filter(kind=e.CHARGE).values("container_id", "currency")
                           .annotate(count=Count("id"), amount=Sum("amount")).order_by("-amount")[:top]],
            "top_payers": [dict(g) for g in ok.filter(kind=e.CHARGE).exclude(account="")
                           .values("account", "account_name", "currency")
                           .annotate(count=Count("id"), amount=Sum("amount")).order_by("-amount")[:top]],
        }

    def purposes(self, most: int) -> list[str]:
        return list(m.Payment.objects.exclude(purpose="").values_list("purpose", flat=True).distinct()[:most])

    def page(self, container_id: UUID | None, before: str | None, limit: int, *, kind: str | None = None,
             status: str | None = None, purpose: str | None = None, reference: str | None = None,
             person: UUID | None = None, provider: str | None = None,
             method: str | None = None, test: bool | None = False) -> list[e.Payment]:
        rows = m.Payment.objects.all() if container_id is None else m.Payment.objects.filter(container_id=container_id)
        if test is not None:
            rows = rows.filter(test=test)
        for name, value in (("kind", kind), ("status", status), ("purpose", purpose), ("reference", reference),
                            ("provider", provider), ("method", method)):
            if value is not None:
                rows = rows.filter(**{name: value})
        if person is not None:
            rows = rows.filter(Q(person=person) | Q(created_by=person))
        if before:
            rows = rows.filter(id__lt=before)
        return [self._record(r) for r in rows.order_by("-id")[:limit]]

    def totals(self, since, currency: str | None = None) -> list[dict]:
        rows = m.Payment.objects.filter(created_at__gte=since, test=False)
        if currency:
            rows = rows.filter(currency=currency)
        grouped = (rows.annotate(day=TruncDate("created_at")).values("day", "kind", "status", "currency")
                   .annotate(count=Count("id"), amount=Sum("amount"), fee=Sum("fee")).order_by("day"))
        return [dict(g) for g in grouped]

    def place_totals(self, container_id, since, until, test: bool = False) -> list[dict]:
        rows = m.Payment.objects.filter(container_id=container_id, test=test, created_at__gte=since,
                                        created_at__lt=until)
        grouped = (rows.values("kind", "status", "currency")
                   .annotate(count=Count("id"), amount=Sum("amount"), fee=Sum("fee")).order_by("currency"))
        return [dict(g) for g in grouped]

    def waiting(self, sent_before, limit: int) -> list[e.Payment]:
        rows = m.Payment.objects.filter(status__in=(e.PENDING, e.SENT), created_at__lt=sent_before)
        return [self._record(r) for r in rows.order_by("id")[:limit]]

    def waiting_count(self, sent_before) -> int:
        return m.Payment.objects.filter(status__in=(e.PENDING, e.SENT), created_at__lt=sent_before).count()

    def refunds_of(self, payment_id: UUID) -> list[e.Payment]:
        return [self._record(r) for r in m.Payment.objects.filter(refund_of=payment_id).order_by("id")]

    def refunding(self, payment_id: UUID) -> Decimal:
        total = m.Payment.objects.filter(refund_of=payment_id, status__in=WAITING).aggregate(t=Sum("amount"))["t"]
        return total or Decimal("0")

    def of_person(self, person_id: UUID, limit: int = 10000) -> list[e.Payment]:
        rows = m.Payment.objects.filter(Q(person=person_id) | Q(created_by=person_id)).order_by("id")
        return [self._record(r) for r in rows[:limit]]

    def forget_person(self, person_id: UUID) -> int:
        changed = 0
        for row in m.Payment.objects.filter(person=person_id):
            row.account, row.account_name, row.person = mask(row.account), "", None
            row.save(update_fields=["account", "account_name", "person"])
            changed += 1
        return changed + m.Payment.objects.filter(created_by=person_id).update(created_by=None)


def _account(row: m.Account) -> g.Account:
    return g.Account(**{f.name: getattr(row, f.name) for f in fields(g.Account)})


def _posting(row: m.Posting, lines: list[m.Line] | None = None) -> g.Posting:
    found = lines if lines is not None else list(row.lines.order_by("id"))
    values = {f.name: getattr(row, f.name) for f in fields(g.Posting) if f.name != "lines"}
    return g.Posting(lines=[g.Line(x.account_id, x.amount, x.balance_after) for x in found], **values)


class Ledger:
    def account(self, key: str) -> g.Account | None:
        row = m.Account.objects.filter(key=key).first()
        return None if row is None else _account(row)

    def account_by_id(self, account_id: UUID) -> g.Account | None:
        row = m.Account.objects.filter(id=account_id).first()
        return None if row is None else _account(row)

    def open(self, account: g.Account) -> g.Account:
        values = {f.name: getattr(account, f.name) for f in fields(account) if f.name not in ("id", "key")}
        try:
            with transaction.atomic():
                row, _ = m.Account.objects.get_or_create(key=account.key, defaults={"id": account.id, **values})
        except IntegrityError:  # someone opened it at the same moment
            row = m.Account.objects.get(key=account.key)
        return _account(row)

    def locked(self, account_ids: list[UUID]) -> dict[UUID, g.Account]:
        rows = m.Account.objects.select_for_update().filter(id__in=set(account_ids)).order_by("id")
        return {row.id: _account(row) for row in rows}

    def set_status(self, account_id: UUID, status: str) -> None:
        m.Account.objects.filter(id=account_id).update(status=status)

    def accounts(self, *, kind: str | None = None, currency: str | None = None,
                 container_id: UUID | None = None, provider: str | None = None) -> list[g.Account]:
        rows = m.Account.objects.all()
        for name, value in (("kind", kind), ("currency", currency), ("container_id", container_id),
                            ("provider", provider)):
            if value is not None:
                rows = rows.filter(**{name: value})
        return [_account(r) for r in rows.order_by("kind", "currency", "key")[:1000]]

    def posting(self, key: str) -> g.Posting | None:
        row = m.Posting.objects.filter(key=key).first()
        return None if row is None else _posting(row)

    def posting_by_id(self, posting_id: UUID) -> g.Posting | None:
        row = m.Posting.objects.filter(id=posting_id).first()
        return None if row is None else _posting(row)

    def write(self, posting: g.Posting, balances: dict[UUID, Decimal]) -> None:
        values = {f.name: getattr(posting, f.name) for f in fields(posting) if f.name not in ("id", "lines")}
        row = m.Posting.objects.create(id=posting.id, **values)
        m.Line.objects.bulk_create([m.Line(posting=row, account_id=x.account_id, amount=x.amount,
                                           balance_after=x.balance_after) for x in posting.lines])
        for account_id, balance in balances.items():
            m.Account.objects.filter(id=account_id).update(balance=balance)

    def mark_reversed(self, posting_id: UUID, by: UUID) -> None:
        m.Posting.objects.filter(id=posting_id).update(reversed_by=by)

    def postings(self, before: str | None, limit: int, *, account_id: UUID | None = None,
                 container_id: UUID | None = None, payment_id: UUID | None = None) -> list[g.Posting]:
        rows = m.Posting.objects.all()
        if account_id is not None:
            rows = rows.filter(lines__account_id=account_id).distinct()
        if container_id is not None:
            rows = rows.filter(container_id=container_id)
        if payment_id is not None:
            rows = rows.filter(payment_id=payment_id)
        if before:
            rows = rows.filter(id__lt=before)
        return [_posting(r) for r in rows.order_by("-id").prefetch_related("lines")[:limit]]

    def lines_of(self, account_id: UUID, before: int | None, limit: int) -> list[g.Entry]:
        rows = m.Line.objects.filter(account_id=account_id).select_related("posting")
        if before:
            rows = rows.filter(id__lt=before)
        return [g.Entry(x.id, _posting(x.posting, []), g.Line(x.account_id, x.amount, x.balance_after))
                for x in rows.order_by("-id")[:limit]]

    def unbalanced(self, limit: int) -> list[tuple[UUID, Decimal]]:
        rows = (m.Line.objects.values("posting_id").annotate(total=Sum("amount")).exclude(total=0)
                .order_by("posting_id")[:limit])
        return [(r["posting_id"], r["total"]) for r in rows]

    def drifted(self, limit: int) -> list[tuple[UUID, Decimal, Decimal]]:
        out = []
        sums = dict(m.Line.objects.values_list("account_id").annotate(total=Sum("amount")))
        for row in m.Account.objects.order_by("id"):
            total = sums.get(row.id) or Decimal("0")
            if total != row.balance:
                out.append((row.id, row.balance, total))
                if len(out) >= limit:
                    break
        return out

    def in_custody(self, container_id: UUID) -> bool:
        return m.Custody.objects.filter(container_id=container_id).exists()

    def set_custody(self, container_id: UUID, held: bool, by: UUID | None) -> None:
        if held:
            m.Custody.objects.get_or_create(container_id=container_id, defaults={"since": timezone.now(), "by": by})
        else:
            m.Custody.objects.filter(container_id=container_id).delete()

    def custody(self) -> list[UUID]:
        return list(m.Custody.objects.order_by("since").values_list("container_id", flat=True))


class Fees:
    KEY = ("direction", "provider", "method", "currency", "container_id")

    @staticmethod
    def _rule(row: m.FeeRule) -> f.FeeRule:
        return f.FeeRule(**{x.name: getattr(row, x.name) for x in fields(f.FeeRule)})

    def all(self, direction: str | None = None) -> list[f.FeeRule]:
        rows = m.FeeRule.objects.all() if direction is None else m.FeeRule.objects.filter(direction=direction)
        return [self._rule(r) for r in rows.order_by("direction", "provider", "method", "currency", "id")[:1000]]

    def get(self, rule_id: UUID) -> f.FeeRule | None:
        row = m.FeeRule.objects.filter(id=rule_id).first()
        return None if row is None else self._rule(row)

    def put(self, rule: f.FeeRule) -> f.FeeRule:
        key = {k: getattr(rule, k) for k in self.KEY}
        values = {x.name: getattr(rule, x.name) for x in fields(rule) if x.name not in ("id", *self.KEY)}
        row, _ = m.FeeRule.objects.update_or_create(**key, defaults=values, create_defaults={"id": rule.id, **values})
        return self._rule(row)

    def remove(self, rule_id: UUID) -> bool:
        return m.FeeRule.objects.filter(id=rule_id).delete()[0] > 0


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.payments = Payments()
        self.ledger = Ledger()
        self.fees = Fees()
        self.saved = saved
