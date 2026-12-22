"""Affiliates' records in Django."""
from __future__ import annotations

from dataclasses import fields
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import F

from siliconie.kernel import plugin

from ..application.ports import Store
from ..domain import entities as e
from . import models as m

_PR = [f.name for f in fields(e.Program)]
_A = [f.name for f in fields(e.Affiliate)]
_R = [f.name for f in fields(e.Referral)]
_C = [f.name for f in fields(e.Commission)]
_PO = [f.name for f in fields(e.Payout)]


def _program(r: m.Program) -> e.Program:
    return e.Program(**{k: getattr(r, k) for k in _PR})


def _affiliate(r: m.Affiliate) -> e.Affiliate:
    return e.Affiliate(**{k: getattr(r, k) for k in _A})


def _referral(r: m.Referral) -> e.Referral:
    return e.Referral(**{k: getattr(r, k) for k in _R})


def _commission(r: m.Commission) -> e.Commission:
    return e.Commission(**{k: getattr(r, k) for k in _C})


def _payout(r: m.Payout) -> e.Payout:
    values = {k: getattr(r, k) for k in _PO}
    values["commissions"] = [UUID(str(x)) for x in r.commissions]
    return e.Payout(**values)


class Programs:
    def of(self, place: UUID) -> e.Program | None:
        r = m.Program.objects.filter(container_id=place).first()
        return _program(r) if r else None

    def add(self, item: e.Program) -> None:
        m.Program.objects.create(**{k: getattr(item, k) for k in _PR})

    def save(self, item: e.Program) -> None:
        m.Program.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _PR if k != "id"})


class Affiliates:
    def get(self, affiliate_id: UUID) -> e.Affiliate | None:
        r = m.Affiliate.objects.filter(id=affiliate_id).first()
        return _affiliate(r) if r else None

    def locked(self, affiliate_id: UUID) -> e.Affiliate | None:
        r = m.Affiliate.objects.select_for_update().filter(id=affiliate_id).first()
        return _affiliate(r) if r else None

    def by_code(self, code: str) -> e.Affiliate | None:
        r = m.Affiliate.objects.filter(code=code).first()
        return _affiliate(r) if r else None

    def of_person(self, person: UUID) -> list[e.Affiliate]:
        return [_affiliate(r) for r in m.Affiliate.objects.filter(person=person).order_by("joined_at")]

    def find(self, place: UUID, person: UUID) -> e.Affiliate | None:
        r = m.Affiliate.objects.filter(container_id=place, person=person).first()
        return _affiliate(r) if r else None

    def page(self, place: UUID, status: str, after: str | None, limit: int) -> list[e.Affiliate]:
        rows = m.Affiliate.objects.filter(container_id=place)
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__gt=after)
        return [_affiliate(r) for r in rows.order_by("id")[:limit]]

    def add(self, item: e.Affiliate) -> None:
        m.Affiliate.objects.create(**{k: getattr(item, k) for k in _A})

    def save(self, item: e.Affiliate) -> None:
        m.Affiliate.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _A if k not in ("id", "clicks")})

    def clicked(self, affiliate_id: UUID) -> None:
        m.Affiliate.objects.filter(id=affiliate_id).update(clicks=F("clicks") + 1)


class Referrals:
    def current(self, place: UUID, buyer: UUID) -> e.Referral | None:
        r = m.Referral.objects.filter(container_id=place, buyer=buyer).first()
        return _referral(r) if r else None

    def put(self, item: e.Referral) -> None:
        m.Referral.objects.update_or_create(container_id=item.container_id, buyer=item.buyer, defaults={
            "id": item.id, "affiliate_id": item.affiliate_id, "at": item.at, "expires_at": item.expires_at,
            "subject": item.subject})

    def count(self, affiliate_id: UUID, subject: str = e.PERSON) -> int:
        return m.Referral.objects.filter(affiliate_id=affiliate_id, subject=subject).count()

    def places(self, place: UUID, affiliate: UUID | None, after: str | None, limit: int) -> list[e.Referral]:
        rows = m.Referral.objects.filter(container_id=place, subject=e.PLACE)
        if affiliate:
            rows = rows.filter(affiliate_id=affiliate)
        if after:
            rows = rows.filter(id__gt=after)
        return [_referral(r) for r in rows.order_by("id")[:limit]]

    def forget_buyer(self, buyer: UUID) -> list[e.Referral]:
        rows = list(m.Referral.objects.filter(buyer=buyer, subject=e.PERSON))
        m.Referral.objects.filter(buyer=buyer, subject=e.PERSON).delete()
        return [_referral(r) for r in rows]


class Commissions:
    def get(self, commission_id: UUID) -> e.Commission | None:
        r = m.Commission.objects.filter(id=commission_id).first()
        return _commission(r) if r else None

    def locked(self, commission_id: UUID) -> e.Commission | None:
        r = m.Commission.objects.select_for_update().filter(id=commission_id).first()
        return _commission(r) if r else None

    def of_order(self, order_id: UUID) -> list[e.Commission]:
        return [_commission(r) for r in m.Commission.objects.filter(order_id=order_id).order_by("created_at", "id")]

    def add(self, item: e.Commission) -> bool:
        try:
            with transaction.atomic():
                m.Commission.objects.create(**{k: getattr(item, k) for k in _C})
        except IntegrityError:
            return False
        return True

    def save(self, item: e.Commission) -> None:
        m.Commission.objects.filter(id=item.id).update(**{k: getattr(item, k) for k in _C if k != "id"})

    def page(self, place: UUID, affiliate: UUID | None, status: str, after: str | None,
             limit: int) -> list[e.Commission]:
        rows = m.Commission.objects.filter(container_id=place)
        if affiliate:
            rows = rows.filter(affiliate_id=affiliate)
        if status:
            rows = rows.filter(status=status)
        if after:
            rows = rows.filter(id__gt=after)
        return [_commission(r) for r in rows.order_by("id")[:limit]]

    def approved_unpaid(self, affiliate_id: UUID, currency: str) -> list[e.Commission]:
        rows = m.Commission.objects.select_for_update().filter(affiliate_id=affiliate_id, currency=currency,
                                                               status=e.APPROVED, payout_id__isnull=True)
        return [_commission(r) for r in rows.order_by("created_at", "id")]

    def of_affiliate(self, affiliate_id: UUID) -> list[e.Commission]:
        return [_commission(r) for r in m.Commission.objects.filter(affiliate_id=affiliate_id).order_by("id")]

    def of_buyer(self, buyer: UUID) -> list[e.Commission]:
        return [_commission(r) for r in m.Commission.objects.filter(buyer=buyer).order_by("id")]


class Payouts:
    def add(self, item: e.Payout) -> None:
        values = {k: getattr(item, k) for k in _PO}
        values["commissions"] = [str(x) for x in item.commissions]
        m.Payout.objects.create(**values)

    def page(self, place: UUID, affiliate: UUID | None, after: str | None, limit: int) -> list[e.Payout]:
        rows = m.Payout.objects.filter(container_id=place)
        if affiliate:
            rows = rows.filter(affiliate_id=affiliate)
        if after:
            rows = rows.filter(id__gt=after)
        return [_payout(r) for r in rows.order_by("id")[:limit]]

    def of_affiliate(self, affiliate_id: UUID) -> list[e.Payout]:
        return [_payout(r) for r in m.Payout.objects.filter(affiliate_id=affiliate_id).order_by("-created_at")]


@plugin("django", default=True)
class DjangoStore(Store):
    def __init__(self) -> None:
        self.programs = Programs()
        self.affiliates = Affiliates()
        self.referrals = Referrals()
        self.commissions = Commissions()
        self.payouts = Payouts()
