"""Telling the person who made a claim that it was decided, expires soon, or has expired. Types start with
``verification.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.notifications.interface import api as notifications

from ..application.ports import store
from ..domain import entities as e


def _tell(claim: e.Claim, kind: str, title: str, body: str = "") -> None:
    who = [claim.person_id if claim.own else claim.submitted_by]
    if who[0] is None and not claim.own:
        who = _owners(claim.container_id)  # verified by hand by staff: nobody in the place sent it, so its owners
    who = [p for p in who if p is not None]
    if not who:
        return
    with system_context(claim.container_id) as there:
        notifications.notify(there, who, f"verification.{kind}", title, body=body, container=claim.container_id,
                             link=f"/verification/{claim.id}")


def _owners(place: Any) -> list:
    try:
        from siliconie.authority.interface import api as authority
    except ImportError:  # no roles installed: nobody to tell
        return []
    return list(authority.owners(place))


@on("verification.claim.decided")
def decided(ctx: Context, event: Any) -> None:
    claim = store().claims.get(event.claim)
    if claim is None:
        return
    if claim.status == e.VERIFIED:
        _tell(claim, "verified", _("Verified: %(title)s") % {"title": claim.title},
              _("Valid until %(day)s.") % {"day": date_format(claim.valid_until, "j F Y")}
              if claim.valid_until else "")
    elif claim.status == e.REJECTED:
        _tell(claim, "rejected", _("Not verified: %(title)s") % {"title": claim.title}, claim.note)
    elif claim.status == e.REVOKED:
        _tell(claim, "revoked", _("Verification withdrawn: %(title)s") % {"title": claim.title},
              claim.revoked_reason)


@on("verification.claim.expiring")
def expiring(ctx: Context, event: Any) -> None:
    claim = store().claims.get(event.claim)
    if claim is not None:
        _tell(claim, "expiring", _("Renew soon: %(title)s") % {"title": claim.title},
              _("Its verification ends on %(day)s.") % {"day": date_format(event.valid_until, "j F Y")})


@on("verification.claim.expired")
def expired(ctx: Context, event: Any) -> None:
    claim = store().claims.get(event.claim)
    if claim is not None:
        _tell(claim, "expired", _("Verification ended: %(title)s") % {"title": claim.title},
              _("Make the claim again to be verified."))


PLUGINS: list[Any] = []
LISTENERS = [decided, expiring, expired]
