"""Changes to a signed contract: a changed bill, more time, or both. They count once both sides agreed."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint
from siliconie.boq.interface import api as boq

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import agreements, certificates
from .events import ChangeAnswered, ChangeOffered
from .ports import CHANGE, as_uuid, now, store

WAITING = (e.PROPOSED, e.OFFERED)


def open_one(c: e.Contract) -> e.Change | None:
    return next((x for x in store().changes.of(c.id) if x.status in WAITING), None)


def get(c: e.Contract, change_id: Any) -> e.Change:
    found = store().changes.get(as_uuid(change_id, "no_such_contract_change"))
    if found is None or found.contract_id != c.id:
        raise Refused("no_such_contract_change")
    return found


def propose(ctx: Context, contract_id: Any, title: str, reason: str, *, days: int = 0, new_bill: bool = False
            ) -> e.Change:
    """``new_bill`` takes the bill as it stands in boq. It goes to approval, then to the contractor."""
    c = agreements.get(ctx, contract_id, e.ACTIVE, e.COMPLETED, lock=True)
    if open_one(c) is not None:
        raise Refused("contract_change_open")
    days = rules.whole(days, "days", 0, 3650)
    if days and c.status == e.COMPLETED:
        raise Refused("contract_is_completed")
    if not days and not new_bill:
        raise Rejected("days", "contract_change_nothing")
    made = e.Change(id=new_id(), contract_id=c.id, container_id=c.container_id,
                    number=len(store().changes.of(c.id)) + 1, title=rules.text(title, "title", 200, required=True),
                    reason=rules.text(reason, "reason", 4000, required=True), days=days, before=c.sum, after=c.sum,
                    proposed_by=ctx.actor.id, created_at=now())
    if new_bill:
        made.version_id = boq.freeze(ctx, c.bill_id, made.title)["id"]
        boq.may_follow(made.version_id, c.offer_id)
        made.after = Decimal(boq.priced(made.version_id, c.offer_id)["total"])
        if made.after <= 0:
            raise Refused("contract_lines_unpriced")
    store().changes.add(made)
    approvals.ask(ctx, CHANGE, made.id, made.reason[:2000])
    return store().changes.get(made.id) or made


def take_back(ctx: Context, contract_id: Any, change_id: Any) -> e.Change:
    c = agreements.get(ctx, contract_id, lock=True)
    made = get(c, change_id)
    if made.status not in WAITING:
        raise Refused("contract_change_finished")
    waiting = made.status == e.PROPOSED
    _finish(made, e.TAKEN_BACK)
    if waiting:
        approvals.drop(ctx, CHANGE, made.id)
    return made


def _finish(made: e.Change, status: str) -> None:
    made.status, made.finished_at = status, now()
    store().changes.save(made)


def answer(ctx: Context, c: e.Contract, change_id: Any, agree: bool, reason: str) -> e.Change:
    """The contractor's word. The contract is held."""
    made = get(c, change_id)
    if made.status != e.OFFERED or c.status not in (e.ACTIVE, e.COMPLETED):
        raise Refused("contract_change_finished")
    if agree:
        if made.version_id is not None:
            boq.may_follow(made.version_id, c.offer_id)
            c.version_id, c.sum = made.version_id, made.after
            certificates.move_on(c)
        if made.days and c.ends_on:
            c.ends_on += timedelta(days=made.days)
            agreements.remind(c, "end", c.ends_on)
        store().contracts.save(c)
    else:
        made.answer = rules.text(reason, "reason", 2000, required=True)
    _finish(made, e.AGREED if agree else e.REFUSED)
    ctx.emit(ChangeAnswered(change=made.id, contract=c.id, container=c.container_id, agreed=agree))
    return made


def not_approved(change_id: UUID, status: str) -> None:
    made = store().changes.get(change_id)
    if made is None or store().contracts.locked(made.contract_id) is None:
        return
    made = store().changes.get(change_id)
    if made is not None and made.status == e.PROPOSED:
        _finish(made, status)


class ChangeApproval(Subject):
    type = CHANGE
    label = "Contract changes"

    def describe(self, ctx: Context, subject_id: str) -> About | None:
        made = store().changes.get(UUID(subject_id))
        if made is None or made.container_id != ctx.container.id or made.status != e.PROPOSED:
            return None
        c = store().contracts.get(made.contract_id)
        assert c is not None
        return About(title=f"{c.title}: {made.title}", amount=abs(made.after - made.before), currency=c.currency,
                     fingerprint=fingerprint(made.version_id, made.after, made.days),
                     involved=agreements.involved(c, made.proposed_by))

    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        made = store().changes.get(UUID(subject_id))
        c = store().contracts.locked(made.contract_id) if made else None
        made = store().changes.get(UUID(subject_id))
        if made is None or c is None or made.status != e.PROPOSED:
            raise Refused("contract_change_finished")
        made.status = e.OFFERED
        store().changes.save(made)
        ctx.emit(ChangeOffered(change=made.id, contract=c.id, container=c.container_id))

    def rejected(self, ctx: Context, subject_id: str, request: Any) -> None:
        not_approved(UUID(subject_id), e.REFUSED)
