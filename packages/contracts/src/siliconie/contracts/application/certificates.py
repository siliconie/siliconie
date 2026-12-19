"""Certificates: claimed or started, valued, approved, certified. One at a time. The contract is held throughout."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id
from siliconie.kernel.isolation import system_context

from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint
from siliconie.boq.interface import api as boq

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import agreements, documents, people
from .events import CertificateCertified, CertificateClaimed, CertificateDue, CertificateReturned
from .ports import CERTIFICATE, as_uuid, now, store, today


# -- reading --------------------------------------------------------------------------------------------------------
def get(c: e.Contract, certificate_id: Any, *statuses: str) -> e.Certificate:
    found = store().certificates.get(as_uuid(certificate_id, "no_such_certificate"))
    if found is None or found.contract_id != c.id:
        raise Refused("no_such_certificate")
    if statuses and found.status not in statuses:
        raise Refused(f"certificate_is_{found.status}")
    return found


def certified(c: e.Contract) -> list[tuple[e.Certificate, e.Statement]]:
    """Oldest first."""
    return [(x, e.Statement.read(x.statement)) for x in store().certificates.of(c.id) if x.status == e.CERTIFIED]


def last(c: e.Contract) -> e.Statement | None:
    found = certified(c)
    return found[-1][1] if found else None


def open_one(c: e.Contract) -> e.Certificate | None:
    return next((x for x in store().certificates.of(c.id) if x.status != e.CERTIFIED), None)


def measured(cert: e.Certificate) -> dict[str, Any] | None:
    """The work behind it, in boq."""
    if cert.measurement_id is None:
        return None
    with system_context(cert.container_id) as there:
        return boq.measurement(there, cert.measurement_id)


def statement(c: e.Contract, cert: e.Certificate) -> e.Statement:
    """As it was certified, or as it would be now."""
    if cert.status == e.CERTIFIED:
        return e.Statement.read(cert.statement)
    before, work = last(c), measured(cert)
    amount = Decimal(work["value"]) if work else before.work if before else e.ZERO
    return rules.statement(c, cert, amount, before)


# -- starting -------------------------------------------------------------------------------------------------------
def _start(c: e.Contract, kind: str, *, by_contractor: bool) -> e.Certificate:
    done = certified(c)
    before = done[-1][1] if done else None
    rules.may_be(kind, c, before, today(c.container_id))
    cert = e.Certificate(id=new_id(), contract_id=c.id, container_id=c.container_id, number=len(done) + 1, kind=kind,
                         status=e.DRAFT if by_contractor else e.SUBMITTED, by_contractor=by_contractor,
                         damages=before.damages if before else e.ZERO, valued_on=today(c.container_id),
                         created_at=now())
    if kind != e.ADVANCE:
        cert.measurement_id = _measure(c)["id"]
    store().certificates.add(cert)
    return cert


def _measure(c: e.Contract) -> dict[str, Any]:
    with system_context(c.container_id) as there:
        return boq.measure(there, c.bill_id, offer_id=c.offer_id, version_id=c.version_id)


def _drop(cert: e.Certificate) -> None:
    """Remove one nobody certified, with its measurement."""
    store().certificates.remove(cert.id)
    if cert.measurement_id is not None:
        with system_context(cert.container_id) as there:
            boq.measure_remove(there, cert.measurement_id)


def move_on(c: e.Contract) -> None:
    """The contract's bill changed while a certificate is being prepared: carry on with the new one."""
    cert = open_one(c)
    if cert is None or cert.measurement_id is None:
        return
    if cert.status == e.APPROVING:
        raise Refused("contract_certificate_waiting")
    done = _quantities(cert)
    with system_context(c.container_id) as there:
        boq.measure_remove(there, cert.measurement_id)
        started = _measure(c)
        cert.measurement_id = started["id"]
        kept = {str(x["line"]) for x in started["lines"]}
        boq.measure_set(there, cert.measurement_id, {k: v for k, v in done.items() if k in kept})
    store().certificates.save(cert)


def _quantities(cert: e.Certificate) -> dict[str, str]:
    found = measured(cert)
    return {str(x["line"]): x["done"] for x in found["lines"]} if found else {}


def _set(c: e.Contract, cert: e.Certificate, quantities: dict[str, Any]) -> None:
    if cert.measurement_id is None:
        raise Refused("certificate_not_measured")
    with system_context(c.container_id) as there:
        boq.measure_set(there, cert.measurement_id, quantities)


def _within_the_bill(c: e.Contract, cert: e.Certificate) -> None:
    found = measured(cert)
    if found and found["over"] and not c.remeasured:
        raise Refused("certificate_over_measured")


# -- the contractor's claim -----------------------------------------------------------------------------------------
def claim(c: e.Contract) -> e.Certificate:
    agreements.check(c, (e.ACTIVE, e.COMPLETED))
    if open_one(c) is not None:
        raise Refused("certificate_open")
    return _start(c, e.INTERIM, by_contractor=True)


def claim_save(ctx: Context, c: e.Contract, certificate_id: Any, given: dict[str, Any]) -> e.Certificate:
    """Say what is done to date; lines not named stay as they are."""
    agreements.check(c, (e.ACTIVE, e.COMPLETED))
    cert = get(c, certificate_id, e.DRAFT)
    if "quantities" in given:
        _set(c, cert, given["quantities"])
    if "note" in given:
        cert.note = rules.text(given["note"], "note", 4000)
    if "documents" in given:
        cert.documents = documents.keep(ctx, documents.home(c.place_id), CERTIFICATE, cert.documents,
                                        given["documents"])
    store().certificates.save(cert)
    return cert


def claim_submit(ctx: Context, c: e.Contract, certificate_id: Any) -> e.Certificate:
    agreements.check(c, (e.ACTIVE, e.COMPLETED))
    cert = get(c, certificate_id, e.DRAFT)
    _within_the_bill(c, cert)
    found = measured(cert)
    assert found is not None
    cert.claimed, cert.claim = Decimal(found["value"]), {k: v for k, v in _quantities(cert).items() if v != "0"}
    cert.status, cert.submitted_at, cert.reason = e.SUBMITTED, now(), ""
    store().certificates.save(cert)
    ctx.emit(CertificateClaimed(certificate=cert.id, contract=c.id, container=c.container_id))
    return cert


def claim_remove(c: e.Contract, certificate_id: Any) -> None:
    cert = get(c, certificate_id, e.DRAFT)
    _drop(cert)
    documents.drop(documents.home(c.place_id), cert.documents)


# -- valuing --------------------------------------------------------------------------------------------------------
def start(ctx: Context, contract_id: Any, kind: str) -> e.Certificate:
    """Staff start one themselves. A claim the contractor has not submitted gives way to it."""
    c = agreements.get(ctx, contract_id, e.ACTIVE, e.COMPLETED, e.TERMINATED, lock=True)
    people.impartial(ctx, c)
    if kind not in (e.INTERIM, e.ADVANCE, e.FINAL):
        raise Rejected("kind", "invalid_contract_choice")
    waiting = open_one(c)
    if waiting is not None:
        if waiting.status != e.DRAFT:
            raise Refused("certificate_open")
        claim_remove(c, waiting.id)
    return _start(c, kind, by_contractor=False)


def value(ctx: Context, contract_id: Any, certificate_id: Any, given: dict[str, Any]) -> e.Certificate:
    """Correct the work done, and set damages and other deductions."""
    c = agreements.get(ctx, contract_id, lock=True)
    people.impartial(ctx, c)
    cert = get(c, certificate_id, e.SUBMITTED)
    if "quantities" in given:
        _set(c, cert, given["quantities"])
    if "valued_on" in given:
        before = certified(c)
        if given["valued_on"] > today(c.container_id) or (
                before and before[-1][0].valued_on and given["valued_on"] < before[-1][0].valued_on):
            raise Rejected("valued_on", "contract_day_wrong")
        cert.valued_on = given["valued_on"]
    assert cert.valued_on
    if "damages" in given:
        cert.damages = rules.money(given["damages"], "damages", zero=True)
        if cert.damages > rules.most_damages(c, cert.valued_on):
            raise Rejected("damages", "contract_damages_too_high")
    if "deductions" in given:
        before_this = last(c)
        cert.deductions = rules.deductions(given["deductions"], before_this.deducted if before_this else e.ZERO)
    if "remarks" in given:
        cert.remarks = rules.text(given["remarks"], "remarks", 4000)
    cert.valued_by = ctx.actor.id
    store().certificates.save(cert)
    return cert


def send_back(ctx: Context, contract_id: Any, certificate_id: Any, reason: str) -> e.Certificate:
    """Ask the contractor to put their claim right. What they claimed comes back with it."""
    c = agreements.get(ctx, contract_id, e.ACTIVE, e.COMPLETED, lock=True)
    people.impartial(ctx, c)
    cert = get(c, certificate_id, e.SUBMITTED)
    if not cert.by_contractor:
        raise Refused("certificate_not_claimed")
    cert.reason = rules.text(reason, "reason", 2000, required=True)
    current = _quantities(cert)
    _set(c, cert, {k: cert.claim.get(k, "0") for k in current})
    cert.status, cert.valued_by, cert.deductions = e.DRAFT, None, []
    store().certificates.save(cert)
    ctx.emit(CertificateReturned(certificate=cert.id, contract=c.id, container=c.container_id))
    return cert


def remove(ctx: Context, contract_id: Any, certificate_id: Any) -> None:
    """Drop one staff started."""
    c = agreements.get(ctx, contract_id, lock=True)
    cert = get(c, certificate_id, e.SUBMITTED)
    if cert.by_contractor and c.status != e.TERMINATED:
        raise Refused("certificate_claimed")
    _drop(cert)


# -- certifying -----------------------------------------------------------------------------------------------------
def _ready(c: e.Contract, cert: e.Certificate) -> None:
    from . import changes

    rules.may_be(cert.kind, c, last(c), today(c.container_id))
    _within_the_bill(c, cert)
    if cert.kind == e.FINAL and changes.open_one(c) is not None:
        raise Refused("contract_change_open")


def certify(ctx: Context, contract_id: Any, certificate_id: Any, note: str = "") -> e.Certificate:
    """Ask for approval of what it comes to; where the place needs none, it is certified at once."""
    c = agreements.get(ctx, contract_id, e.ACTIVE, e.COMPLETED, e.TERMINATED, lock=True)
    people.impartial(ctx, c)
    cert = get(c, certificate_id, e.SUBMITTED)
    _ready(c, cert)
    found = statement(c, cert)
    cert.statement, cert.payable = found.kept(), found.payable
    cert.status = e.APPROVING
    store().certificates.save(cert)
    approvals.ask(ctx, CERTIFICATE, cert.id, note)
    return store().certificates.get(cert.id) or cert


def take_back(ctx: Context, contract_id: Any, certificate_id: Any) -> e.Certificate:
    """Change one that waits for approval."""
    c = agreements.get(ctx, contract_id, lock=True)
    cert = get(c, certificate_id, e.APPROVING)
    _again(cert)
    approvals.drop(ctx, CERTIFICATE, cert.id)
    return cert


def _again(cert: e.Certificate) -> None:
    cert.status, cert.statement, cert.payable = e.SUBMITTED, {}, e.ZERO
    store().certificates.save(cert)


def not_approved(certificate_id: UUID) -> None:
    cert = store().certificates.get(certificate_id)
    if cert is None or store().contracts.locked(cert.contract_id) is None:
        return
    cert = store().certificates.get(certificate_id)
    if cert is not None and cert.status == e.APPROVING:
        _again(cert)


def on_due(ctx: Context, certificate_id: UUID, on: date) -> bool:
    cert = store().certificates.get(certificate_id)
    if cert is None or cert.due_on != on or cert.paid >= cert.payable:
        return False
    ctx.emit(CertificateDue(certificate=cert.id, contract=cert.contract_id, container=cert.container_id))
    return True


class CertificateApproval(Subject):
    type = CERTIFICATE
    label = "Payment certificates"

    def describe(self, ctx: Context, subject_id: str) -> About | None:
        cert = store().certificates.get(UUID(subject_id))
        if cert is None or cert.container_id != ctx.container.id or cert.status != e.APPROVING:
            return None
        c = store().contracts.get(cert.contract_id)
        assert c is not None
        return About(title=f"{c.title}: certificate {cert.number}", amount=cert.payable, currency=c.currency,
                     fingerprint=fingerprint(*statement(c, cert).kept().values(), cert.kind, cert.remarks),
                     involved=agreements.involved(c, cert.valued_by))

    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        cert = store().certificates.get(UUID(subject_id))
        c = store().contracts.locked(cert.contract_id) if cert else None
        cert = store().certificates.get(UUID(subject_id))
        if cert is None or c is None or cert.status != e.APPROVING:
            raise Refused("contract_not_waiting")
        _ready(c, cert)
        if statement(c, cert).kept() != cert.statement:
            raise Refused("certificate_changed")
        if cert.measurement_id is not None:
            with system_context(c.container_id) as there:
                boq.measure_finish(there, cert.measurement_id, allow_over=c.remeasured)
        day = today(c.container_id)
        cert.status, cert.certified_at, cert.due_on = e.CERTIFIED, now(), rules.due_on(c, day)
        store().certificates.save(cert)
        found = e.Statement.read(cert.statement)
        if cert.payable:
            agreements.remind(c, "due", cert.due_on, cert.id)
        ctx.emit(CertificateCertified(certificate=cert.id, contract=c.id, container=c.container_id, due=found.due,
                                      vat=found.vat, payable=found.payable, currency=c.currency))
        if cert.kind == e.FINAL:
            agreements.close(ctx, c)

    def rejected(self, ctx: Context, subject_id: str, request: Any) -> None:
        not_approved(UUID(subject_id))
