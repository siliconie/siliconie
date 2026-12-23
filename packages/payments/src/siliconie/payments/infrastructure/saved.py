"""Ways of paying a person chose to keep: only ever saved when they ask while paying (or add one themselves),
shown only to them, removed when they say, and forgotten when their account closes. A card is kept by the
provider; here only its handle (``token``) and a label, never the card number."""
from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from siliconie.kernel import Invalid, NotFound

from . import models as m

MOBILE_MONEY, CARD = "mobile_money", "card"
KINDS = (MOBILE_MONEY, CARD)
MOST = 10  # saved ways per person


def _account(kind: str, account: str) -> str:
    account = " ".join((account or "").split())
    if kind == MOBILE_MONEY:
        account = re.sub(r"[\s\-+()]", "", account)
        if not re.fullmatch(r"\d{9,15}", account):
            raise Invalid(fields={"account": "invalid_phone"})
    elif not account or len(account) > 120:
        raise Invalid(fields={"account": "invalid_account"})
    return account


def shape(r: m.SavedMethod) -> dict[str, Any]:
    shown = r.account if r.kind == CARD else f"{r.account[:-4].rstrip()[:5]}…{r.account[-3:]}"
    return {"id": r.id, "kind": r.kind, "account": r.account, "shown": shown, "network": r.network,
            "provider": r.provider, "label": r.label or shown, "preferred": r.preferred,
            "has_token": bool(r.token), "created_at": r.created_at, "used_at": r.used_at}


def remember(person: UUID, kind: str, account: str, *, network: str = "", provider: str = "", token: str = "",
             label: str = "", prefer: bool = True) -> dict[str, Any]:
    """Keep (or refresh) one way of paying for ``person``; the newest one saved is the one they prefer."""
    if kind not in KINDS:
        raise Invalid(fields={"kind": "invalid_kind"})
    account, now = _account(kind, account), timezone.now()
    with transaction.atomic():
        row = m.SavedMethod.objects.select_for_update().filter(person_id=person, kind=kind, account=account).first()
        if row is None:
            if m.SavedMethod.objects.filter(person_id=person).count() >= MOST:
                raise Invalid(fields={"account": "too_many_saved"})
            row = m.SavedMethod(person_id=person, kind=kind, account=account, created_at=now)
        row.network = network[:40] or row.network
        row.provider = provider[:60] or row.provider
        row.token = token[:255] or row.token
        row.label = label[:80] or row.label
        row.used_at = now
        if prefer:
            m.SavedMethod.objects.filter(person_id=person, preferred=True).exclude(id=row.id).update(preferred=False)
            row.preferred = True
        row.save()
    return shape(row)


def listing(person: UUID) -> list[dict[str, Any]]:
    rows = m.SavedMethod.objects.filter(person_id=person).order_by("-preferred", "-used_at", "-created_at")
    return [shape(r) for r in rows]


def _own(person: UUID, saved: UUID) -> m.SavedMethod:
    row = m.SavedMethod.objects.filter(person_id=person, id=saved).first()
    if row is None:
        raise NotFound(code="saved_method_not_found")
    return row


def prefer(person: UUID, saved: UUID) -> dict[str, Any]:
    row = _own(person, saved)
    with transaction.atomic():
        m.SavedMethod.objects.filter(person_id=person, preferred=True).update(preferred=False)
        row.preferred = True
        row.save(update_fields=["preferred"])
    return shape(row)


def remove(person: UUID, saved: UUID) -> None:
    _own(person, saved).delete()


def forget(person: UUID) -> int:
    return m.SavedMethod.objects.filter(person_id=person).delete()[0]


def export(person: UUID) -> list[dict[str, Any]]:
    return [{k: v for k, v in shape(r).items() if k != "has_token"}
            for r in m.SavedMethod.objects.filter(person_id=person)]
