"""Contracts from draft to their end. Every change to a contract, its changes, certificates and payments holds the
contract first, so they happen one after the other."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint
from siliconie.boq.interface import api as boq

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import documents, people
from .events import (ContractCompleted, ContractDay, ContractDrafted, ContractEnded, ContractSent, ContractSentBack,
                     ContractSigned)
from .ports import CERTIFICATE, CHANGE, CONTRACT, as_uuid, morning, now, store, today

DAY = "contracts.contract.remind"
AWARD = "tender.award"
TERMS = ("vat_rate", "retention_rate", "retention_limit", "release_rate", "advance_rate", "recovery_rate",
         "damages_limit")


def check(c: e.Contract, statuses: tuple[str, ...]) -> e.Contract:
    if statuses and c.status not in statuses:
        raise Refused(f"contract_is_{c.status}")
    return c


def get(ctx: Context, contract_id: Any, *statuses: str, lock: bool = False) -> e.Contract:
    """A contract of the place, in one of these statuses when any is named."""
    key = as_uuid(contract_id, "no_such_contract")
    found = store().contracts.locked(key) if lock else store().contracts.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_contract")
    return check(found, statuses)


def listed(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Contract]:
    return store().contracts.page(ctx.container.id, status, after, limit)


# -- drafts ---------------------------------------------------------------------------------------------------------
def create(ctx: Context, bill_id: Any, given: dict[str, Any], *, place: UUID | None = None,
           person: UUID | None = None) -> e.Contract:
    """From a bill of the place: the rates in it are the ones agreed."""
    if (place is None) == (person is None):
        raise Rejected("place", "contract_place_or_person")
    people.may_contract(ctx, place, person)
    bill = boq.bill(ctx, bill_id)
    c = e.Contract(id=new_id(), container_id=ctx.container.id, title=bill["title"], bill_id=bill["id"],
                   currency=bill["currency"], place_id=place, person_id=person, created_by=ctx.actor.id,
                   created_at=now())
    _details(ctx, c, given)
    store().contracts.add(c)
    return c


def from_award(ctx: Context, award: Any) -> None:
    """A tender's award was accepted. ``award`` is its event; hearing it twice makes one contract."""
    bill = boq.bill(ctx, award.bill)
    place = as_uuid(award.place, "no_such_place") if award.place else None
    c = e.Contract(id=new_id(), container_id=as_uuid(award.container, "no_such_place"), title=bill["title"],
                   bill_id=bill["id"], currency=award.currency, place_id=place,
                   person_id=as_uuid(award.person, "no_such_person") if award.person and place is None else None,
                   source_type=AWARD, source_id=str(award.award), version_id=as_uuid(award.version, "no_such_contract"),
                   offer_id=as_uuid(award.offer, "no_such_contract"), sum=Decimal(str(award.amount)),
                   created_at=now())
    if store().contracts.add(c):
        ctx.emit(ContractDrafted(contract=c.id, container=c.container_id))


def change(ctx: Context, contract_id: Any, given: dict[str, Any]) -> e.Contract:
    c = get(ctx, contract_id, e.DRAFT, lock=True)
    _details(ctx, c, given)
    store().contracts.save(c)
    return c


def _details(ctx: Context, c: e.Contract, given: dict[str, Any]) -> None:
    for name, most in (("title", 200), ("reference", 60), ("description", 10000)):
        if name in given:
            setattr(c, name, rules.text(given[name], name, most, required=name == "title"))
    if c.reference and store().contracts.reference_used(c.container_id, c.reference, c.id):
        raise Rejected("reference", "contract_reference_used")
    for name in TERMS:
        if name in given:
            setattr(c, name, rules.percent(given[name], name))
    if "damages_per_day" in given:
        c.damages_per_day = rules.money(given["damages_per_day"], "damages_per_day", zero=True)
    for name, most in (("payment_days", 365), ("defects_days", 3650)):
        if name in given:
            setattr(c, name, rules.whole(given[name], name, 0, most))
    if "remeasured" in given:
        c.remeasured = bool(given["remeasured"])
    for name in ("starts_on", "ends_on"):
        if name in given:
            setattr(c, name, given[name])
    if "documents" in given:
        c.documents = documents.keep(ctx, c.container_id, CONTRACT, c.documents, given["documents"])


def remove(ctx: Context, contract_id: Any) -> None:
    """Delete a draft. One from an award is cancelled instead."""
    c = get(ctx, contract_id, e.DRAFT, lock=True)
    if c.source_id or c.sent_at is not None:
        raise Refused("contract_cancel_instead")
    store().contracts.remove(c.id)
    documents.drop(c.container_id, c.documents)


# -- agreeing -------------------------------------------------------------------------------------------------------
def send(ctx: Context, contract_id: Any, note: str = "") -> e.Contract:
    """Ask the contractor to accept it. One that no award stands behind needs the place's approval first."""
    c = get(ctx, contract_id, e.DRAFT, lock=True)
    rules.may_send(c)
    c.reason = ""
    if c.source_id:
        _sent(ctx, c)
        return c
    _agree_rates(ctx, c)
    c.status = e.APPROVING
    store().contracts.save(c)
    approvals.ask(ctx, CONTRACT, c.id, note)
    return store().contracts.get(c.id) or c


def _agree_rates(ctx: Context, c: e.Contract) -> None:
    """Freeze the bill, and keep its rates as an offer: later changes to the bill leave them be."""
    version = boq.freeze(ctx, c.bill_id)
    items = [x for x in version["lines"] if x["kind"] == "item"]
    if any(x["rate"] is None for x in items):
        raise Refused("contract_lines_unpriced")
    offer = boq.offer_start(version["id"], CONTRACT, c.id)["id"]
    boq.offer_set(offer, [{"line": x["id"], "rate": x["rate"]} for x in items if not x["provisional"]])
    made = boq.offer_submit(offer)
    c.version_id, c.offer_id, c.sum = version["id"], made["id"], Decimal(made["total"])
    if c.sum <= 0:
        raise Refused("contract_lines_unpriced")


def _sent(ctx: Context, c: e.Contract) -> None:
    c.status, c.sent_at = e.SENT, now()
    store().contracts.save(c)
    ctx.emit(ContractSent(contract=c.id, container=c.container_id))


def take_back(ctx: Context, contract_id: Any) -> e.Contract:
    """Back to a draft, while it waits for approval or for the contractor."""
    c = get(ctx, contract_id, e.APPROVING, e.SENT, lock=True)
    was, c.status = c.status, e.DRAFT
    store().contracts.save(c)
    if was == e.APPROVING:
        approvals.drop(ctx, CONTRACT, c.id)
    return c


def accept(ctx: Context, c: e.Contract) -> None:
    """The contractor signs. The contract is held."""
    check(c, (e.SENT,))
    c.status, c.signed_at, c.signed_by = e.ACTIVE, now(), ctx.actor.id
    c.advance = rules.share(c.sum, c.advance_rate)
    store().contracts.save(c)
    assert c.ends_on
    remind(c, "end", c.ends_on)
    ctx.emit(ContractSigned(contract=c.id, container=c.container_id))


def send_back(ctx: Context, c: e.Contract, reason: str) -> None:
    check(c, (e.SENT,))
    c.reason = rules.text(reason, "reason", 2000, required=True)
    c.status = e.DRAFT
    store().contracts.save(c)
    ctx.emit(ContractSentBack(contract=c.id, container=c.container_id))


# -- ending ---------------------------------------------------------------------------------------------------------
def _settled(c: e.Contract) -> None:
    """No certificate waits for approval: what it comes to depends on how the contract stands."""
    if any(x.status == e.APPROVING for x in store().certificates.of(c.id)):
        raise Refused("contract_certificate_waiting")


def complete(ctx: Context, contract_id: Any, on: date) -> e.Contract:
    """The work is done: part of the retention is released with the next certificate, and the defects period starts.
    The day can be put right until a certificate relied on it."""
    c = get(ctx, contract_id, e.ACTIVE, e.COMPLETED, lock=True)
    people.impartial(ctx, c)
    _settled(c)
    if any(x.statement and x.statement["stage"] != e.ACTIVE for x in store().certificates.of(c.id)):
        raise Refused("contract_completion_certified")
    if on > today(c.container_id) or (c.starts_on and on < c.starts_on):
        raise Rejected("on", "contract_day_wrong")
    c.status, c.completed_on, c.defects_until = e.COMPLETED, on, on + timedelta(days=c.defects_days)
    store().contracts.save(c)
    remind(c, "defects", c.defects_until)
    ctx.emit(ContractCompleted(contract=c.id, container=c.container_id))
    return c


def cancel(ctx: Context, contract_id: Any, reason: str) -> e.Contract:
    """Not go on with it, before it is signed."""
    c = get(ctx, contract_id, e.DRAFT, e.SENT, lock=True)
    _ended(ctx, c, e.CANCELLED, reason)
    return c


def terminate(ctx: Context, contract_id: Any, reason: str) -> e.Contract:
    """Stop the work before it is done. One final certificate can still settle it."""
    c = get(ctx, contract_id, e.ACTIVE, lock=True)
    _settled(c)
    c.ended_on = today(c.container_id)
    for x in store().changes.of(c.id):
        if x.status in (e.PROPOSED, e.OFFERED):
            waiting, x.status, x.finished_at = x.status == e.PROPOSED, e.TAKEN_BACK, now()
            store().changes.save(x)
            if waiting:
                approvals.drop(ctx, CHANGE, x.id)
    _ended(ctx, c, e.TERMINATED, reason)
    return c


def _ended(ctx: Context, c: e.Contract, status: str, reason: str) -> None:
    c.reason = rules.text(reason, "reason", 2000, required=True)
    c.status, c.finished_at = status, now()
    store().contracts.save(c)
    ctx.emit(ContractEnded(contract=c.id, container=c.container_id, status=status))


def close(ctx: Context, c: e.Contract) -> None:
    """Its final certificate is certified."""
    c.status, c.finished_at = e.CLOSED, now()
    store().contracts.save(c)
    ctx.emit(ContractEnded(contract=c.id, container=c.container_id, status=e.CLOSED))


# -- days to remember -----------------------------------------------------------------------------------------------
def remind(c: e.Contract, what: str, on: date, key: Any = None) -> None:
    """A job on the day. It names the day it was planned for, so one that moved leaves it idle."""
    if on >= today(c.container_id):
        key = key or c.id
        jobs.schedule(DAY, {"id": str(key), "what": what, "on": on.isoformat()}, at=morning(c.container_id, on),
                      container=c.container_id, key=f"contracts:{what}:{key}:{on}")


def on_the_day(ctx: Context, contract_id: UUID, what: str, on: date) -> bool:
    c = store().contracts.get(contract_id)
    wanted = None if c is None else c.ends_on if what == "end" and c.status == e.ACTIVE else \
        c.defects_until if what == "defects" and c.status == e.COMPLETED else None
    if c is None or wanted != on:
        return False
    ctx.emit(ContractDay(contract=c.id, container=c.container_id, what=what))
    return True


# -- approval -------------------------------------------------------------------------------------------------------
def involved(c: e.Contract, *others: UUID | None) -> tuple[UUID, ...]:
    return tuple(dict.fromkeys(p for p in (*others, *people.contractor_s(c)) if p is not None))


def withdrawn(ctx: Context, subject_type: str, subject_id: UUID) -> bool:
    """Whether the last request for it was taken back: an old event may come after a new request."""
    last = approvals.latest(ctx, subject_type, subject_id)
    return last is not None and last["status"] == "withdrawn"


def not_approved(contract_id: UUID) -> None:
    c = store().contracts.locked(contract_id)
    if c is not None and c.status == e.APPROVING:
        c.status = e.DRAFT
        store().contracts.save(c)


class ContractApproval(Subject):
    type = CONTRACT
    label = "Contracts"

    def describe(self, ctx: Context, subject_id: str) -> About | None:
        c = store().contracts.get(UUID(subject_id))
        if c is None or c.container_id != ctx.container.id or c.status != e.APPROVING:
            return None
        return About(title=c.title, amount=c.sum, currency=c.currency, involved=involved(c, c.created_by),
                     fingerprint=fingerprint(c.version_id, c.offer_id, c.sum))

    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        c = store().contracts.locked(UUID(subject_id))
        if c is None or c.status != e.APPROVING:
            raise Refused("contract_not_waiting")
        _sent(ctx, c)

    def rejected(self, ctx: Context, subject_id: str, request: Any) -> None:
        not_approved(UUID(subject_id))


SUBJECTS = {CONTRACT, CHANGE, CERTIFICATE}
