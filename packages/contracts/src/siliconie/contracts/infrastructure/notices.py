"""Telling both sides what happened, through notifications, and picking up tenders' awards. Types start with
``contracts.``, so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context

from siliconie.notifications.interface import api as notifications

from ..application import agreements, certificates, changes, people
from ..application.documents import home
from ..application.ports import CERTIFICATE, CHANGE, CONTRACT, store
from ..domain import entities as e


def _contract(event: Any) -> e.Contract:
    found = store().contracts.get(event.contract)
    assert found is not None  # one that was ever sent is never deleted
    return found


def _tell(there: UUID, who: list[UUID], kind: str, title: str, body: str) -> None:
    if who:
        with system_context(there) as ctx:
            notifications.notify(ctx, who, f"contracts.{kind}", title, body=body, container=there)


def _staff(c: e.Contract, kind: str, title: str, body: str = "") -> None:
    _tell(c.container_id, people.staff(c), kind, title % {"title": c.title}, body)


def _contractor(c: e.Contract, kind: str, title: str, body: str = "") -> None:
    _tell(home(c.place_id), people.workers(c), kind, title % {"title": c.title}, body)


def _money(amount: Any, currency: str) -> str:
    return f"{number_format(amount, 2, use_l10n=True, force_grouping=True)} {currency}"


@on("tender.award.accepted")
def awarded(ctx: Context, event: Any) -> None:
    with system_context(event.container) as there:
        agreements.from_award(there, event)


@on("contracts.contract.drafted")
def drafted(ctx: Context, event: Any) -> None:
    _staff(_contract(event), "drafted", _("Fill in the terms of the contract: %(title)s"))


@on("contracts.contract.sent")
def sent(ctx: Context, event: Any) -> None:
    _contractor(_contract(event), "sent", _("A contract waits for you: %(title)s"))


@on("contracts.contract.signed")
def signed(ctx: Context, event: Any) -> None:
    _staff(_contract(event), "signed", _("The contract was accepted: %(title)s"))


@on("contracts.contract.sent_back")
def sent_back(ctx: Context, event: Any) -> None:
    c = _contract(event)
    _staff(c, "sent_back", _("The contractor sent the contract back: %(title)s"), c.reason)


@on("contracts.contract.completed")
def completed(ctx: Context, event: Any) -> None:
    c = _contract(event)
    if c.completed_on and c.defects_until:
        _contractor(c, "completed", _("The work is accepted as complete: %(title)s"),
                    _("Defects are put right until %(day)s.") % {"day": date_format(c.defects_until, "j F Y")})


@on("contracts.contract.ended")
def ended(ctx: Context, event: Any) -> None:
    c = _contract(event)
    if event.status == e.CANCELLED and c.sent_at is not None:
        _contractor(c, "cancelled", _("The contract was cancelled: %(title)s"), c.reason)
    elif event.status == e.TERMINATED:
        _contractor(c, "terminated", _("The contract was terminated: %(title)s"), c.reason)


@on("contracts.contract.day")
def day(ctx: Context, event: Any) -> None:
    c = _contract(event)
    if event.what == "end":
        _staff(c, "end", _("The work is to be done by today: %(title)s"))
        _contractor(c, "end", _("The work is to be done by today: %(title)s"))
    else:
        _staff(c, "defects", _("The final certificate can be made: %(title)s"), _("The defects period is over."))


@on("contracts.change.offered")
def offered(ctx: Context, event: Any) -> None:
    made = store().changes.get(event.change)
    if made is not None:
        _contractor(_contract(event), "change", _("Agree to a change, or not: %(title)s"), made.title)


@on("contracts.change.answered")
def answered(ctx: Context, event: Any) -> None:
    made = store().changes.get(event.change)
    if made is not None:
        title = _("The change was agreed: %(title)s") if event.agreed else _("The change was refused: %(title)s")
        _staff(_contract(event), "change", title, f"{made.title}. {made.answer}".strip())


@on("contracts.certificate.claimed")
def claimed(ctx: Context, event: Any) -> None:
    _staff(_contract(event), "claimed", _("Work to be valued: %(title)s"))


@on("contracts.certificate.returned")
def returned(ctx: Context, event: Any) -> None:
    cert = store().certificates.get(event.certificate)
    if cert is not None:
        _contractor(_contract(event), "returned", _("Put your claim right: %(title)s"), cert.reason)


@on("contracts.certificate.certified")
def certified(ctx: Context, event: Any) -> None:
    c = _contract(event)
    cert = store().certificates.get(event.certificate)
    if cert is not None:
        _contractor(c, "certified", _("A payment was certified: %(title)s"), _money(cert.payable, c.currency))


@on("contracts.certificate.due")
def due(ctx: Context, event: Any) -> None:
    c, cert = _contract(event), store().certificates.get(event.certificate)
    if cert is not None:
        _staff(c, "due", _("A payment is due today: %(title)s"), _money(cert.payable - cert.paid, c.currency))


@on("contracts.payment.recorded")
def paid(ctx: Context, event: Any) -> None:
    c = _contract(event)
    title = _("A payment was sent: %(title)s") if event.kind == e.MONEY else _("Tax was kept back: %(title)s")
    _contractor(c, "paid", title, _money(event.amount, c.currency))
    made = store().payments.get(event.payment)
    if made is not None and made.online and made.recorded_by is not None:
        _tell(c.container_id, [made.recorded_by], "paid", _("Your payment went through: %(title)s") % {
            "title": c.title}, _money(event.amount, c.currency))


@on("contracts.payment.voided")
def voided(ctx: Context, event: Any) -> None:
    c, made = _contract(event), store().payments.get(event.payment)
    _contractor(c, "paid", _("A payment was recorded by mistake: %(title)s"), made.void_reason if made else "")


@on("approvals.request.finished")
def taken_back(ctx: Context, event: Any) -> None:
    """Whoever asked for approval took the request back in approvals, which tells packages only by this event."""
    if event.status != "withdrawn" or event.subject_type not in agreements.SUBJECTS:
        return
    key = UUID(event.subject_id)
    with system_context(event.container) as there:
        if not agreements.withdrawn(there, event.subject_type, key):
            return
        if event.subject_type == CONTRACT:
            agreements.not_approved(key)
        elif event.subject_type == CHANGE:
            changes.not_approved(key, e.TAKEN_BACK)
        elif event.subject_type == CERTIFICATE:
            certificates.not_approved(key)


LISTENERS = [awarded, drafted, sent, signed, sent_back, completed, ended, day, offered, answered, claimed, returned,
             certified, due, paid, voided, taken_back]
