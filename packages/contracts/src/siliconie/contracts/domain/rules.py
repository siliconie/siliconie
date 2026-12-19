"""The rules of contracts, and the one calculation behind every certificate."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

HUNDRED, CENT = Decimal("100"), Decimal("0.01")
MOST = Decimal("1e15")


# -- what people type -----------------------------------------------------------------------------------------------
def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    found = str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def _number(value: Any, field: str, code: str) -> Decimal:
    try:
        found = Decimal(str(value).strip())
    except InvalidOperation:
        raise Rejected(field, code) from None
    if isinstance(value, bool) or not found.is_finite() or abs(found) > MOST or found != found.quantize(CENT):
        raise Rejected(field, code)
    return found.quantize(CENT)


def percent(value: Any, field: str) -> Decimal:
    found = _number(value, field, "invalid_contract_percent")
    if not 0 <= found <= HUNDRED:
        raise Rejected(field, "invalid_contract_percent")
    return found


def money(value: Any, field: str, *, zero: bool = False, below: bool = False) -> Decimal:
    found = _number(value, field, "invalid_contract_amount")
    if (found < 0 and not below) or (found == 0 and not zero):
        raise Rejected(field, "invalid_contract_amount")
    return found


def whole(value: Any, field: str, least: int, most: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
        raise Rejected(field, "out_of_range")
    return value


def ids(value: Any, field: str, most: int) -> list[UUID]:
    try:
        found = list(dict.fromkeys(x if isinstance(x, UUID) else UUID(str(x)) for x in value))
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_contract_list") from None
    if len(found) > most:
        raise Rejected(field, "too_many")
    return found


def deductions(value: Any, taken: Decimal) -> list[dict[str, str]]:
    """``{"title", "amount"}`` each: taken off this certificate, or given back when below 0. No more comes back than
    was ``taken`` before, or it would be a way to pay for work nobody measured."""
    if not isinstance(value, list) or len(value) > e.MAX_DEDUCTIONS:
        raise Rejected("deductions", "invalid_contract_list")
    out = []
    for row in value:
        if not isinstance(row, Mapping) or set(row) - {"title", "amount"}:
            raise Rejected("deductions", "invalid_contract_list")
        out.append({"title": text(row.get("title"), "deductions", 200, required=True),
                    "amount": str(money(row.get("amount"), "deductions", below=True))})
    if taken + sum((Decimal(x["amount"]) for x in out), e.ZERO) < 0:
        raise Rejected("deductions", "contract_gives_back_too_much")
    return out


def may_send(c: e.Contract) -> None:
    """The terms are whole, and make sense together."""
    for name in ("starts_on", "ends_on"):
        if getattr(c, name) is None:
            raise Rejected(name, "required")
    assert c.starts_on and c.ends_on
    if c.ends_on < c.starts_on:
        raise Rejected("ends_on", "contract_ends_before_start")
    if c.retention_rate and not c.retention_limit:
        raise Rejected("retention_limit", "contract_limit_missing")  # it would hold nothing
    if c.damages_per_day and not c.damages_limit:
        raise Rejected("damages_limit", "contract_limit_missing")
    if c.advance_rate and c.recovery_rate < c.advance_rate:
        raise Rejected("recovery_rate", "contract_recovery_too_slow")  # not all back when the work is done


# -- certificates ---------------------------------------------------------------------------------------------------
def share(of: Decimal, rate: Decimal) -> Decimal:
    return (of * rate / HUNDRED).quantize(CENT, ROUND_HALF_UP)


def days_late(c: e.Contract, on: date) -> int:
    until = c.completed_on or c.ended_on or on
    return max(0, (until - c.ends_on).days) if c.ends_on else 0


def most_damages(c: e.Contract, on: date) -> Decimal:
    return min(c.damages_per_day * days_late(c, on), share(c.sum, c.damages_limit)).quantize(CENT)


def stage(c: e.Contract, kind: str) -> str:
    """How far the contract is, as retention sees it."""
    return e.FINAL if kind == e.FINAL else e.COMPLETED if c.completed_on else e.ACTIVE


def statement(c: e.Contract, cert: e.Certificate, work: Decimal, last: e.Statement | None) -> e.Statement:
    """What a certificate comes to, from everything to date. ``work`` is what was measured, ``last`` the certified
    statement before it."""
    at = stage(c, cert.kind)
    withheld = min(share(work, c.retention_rate), share(c.sum, c.retention_limit))
    released = {e.ACTIVE: e.ZERO, e.COMPLETED: share(withheld, c.release_rate), e.FINAL: withheld}[at]
    advance = c.advance if cert.kind == e.ADVANCE else last.advance if last else e.ZERO
    recovered = advance if at != e.ACTIVE else min(advance, share(work, c.recovery_rate))
    if cert.kind == e.ADVANCE:
        recovered = e.ZERO  # it starts coming back with the next work certified
    damages = min(cert.damages, most_damages(c, cert.valued_on)) if cert.valued_on else e.ZERO
    deducted = (last.deducted if last else e.ZERO) + sum((Decimal(x["amount"]) for x in cert.deductions), e.ZERO)
    to_date = work - withheld + released + advance - recovered - damages - deducted
    before = last.certified if last else e.ZERO
    due = max(e.ZERO, to_date - before)
    vat = share(due, c.vat_rate)
    return e.Statement(stage=at, work=work, withheld=withheld, released=released, advance=advance,
                       recovered=recovered, damages=damages, deducted=deducted, to_date=to_date, before=before,
                       due=due, carried=min(e.ZERO, to_date - before), certified=before + due, vat=vat,
                       payable=due + vat)


def may_be(kind: str, c: e.Contract, last: e.Statement | None, today: date) -> None:
    """Whether a certificate of this kind can be made now."""
    if kind == e.ADVANCE:
        if c.status != e.ACTIVE:
            raise Refused(f"contract_is_{c.status}")
        if not c.advance:
            raise Refused("contract_no_advance")
        if last is not None and last.advance:
            raise Refused("contract_advance_certified")
    elif kind == e.FINAL:
        if c.status not in (e.COMPLETED, e.TERMINATED):
            raise Refused("contract_not_completed")
        if c.status == e.COMPLETED and c.defects_until and today < c.defects_until:
            raise Refused("contract_defects_period")
    elif c.status == e.TERMINATED:
        raise Refused("contract_only_final")


def ledger(certified: list[tuple[e.Certificate, e.Statement]]) -> list[dict[str, Any]]:
    """Retention as it moved, from the certified certificates, oldest first."""
    out, withheld, released = [], e.ZERO, e.ZERO
    for cert, s in certified:
        if s.withheld != withheld or s.released != released:
            out.append({"certificate": cert.id, "number": cert.number, "withheld": s.withheld - withheld,
                        "released": s.released - released, "held": s.held})
        withheld, released = s.withheld, s.released
    return out


def due_on(c: e.Contract, certified_on: date) -> date:
    return certified_on + timedelta(days=c.payment_days)
