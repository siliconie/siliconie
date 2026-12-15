"""The clearing agent's work: its tariff, and declarations from draft to cleared. When customs assesses one, the
client owes the agent the duties (which the agent pays customs) and its fee (settlement)."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.settlement.interface import api as settlement

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import DECLARATION, as_uuid, now, refusals, store

DUTIES, FEE = "customs.duties", "customs.fee"


def set_rate(place: UUID, given: dict[str, Any]) -> e.Rate:
    with refusals():
        r = e.Rate(id=new_id(), container_id=place, hs_prefix=rules.hs_code(given.get("hs_prefix"), "hs_prefix",
                                                                            shortest=2),
                   duty=rules.rate(given.get("duty"), "duty"), excise=rules.rate(given.get("excise"), "excise"),
                   vat=rules.rate(given.get("vat"), "vat"), label=rules.text(given.get("label"), "label", 120))
    return store().rates.put(r)


def remove_rate(place: UUID, hs_prefix: str) -> bool:
    with refusals():
        prefix = rules.hs_code(hs_prefix, "hs_prefix", shortest=2)
    return store().rates.remove(place, prefix)


def get(declaration_id: Any) -> e.Declaration:
    try:
        found = store().declarations.get(as_uuid(declaration_id))
    except ValueError:
        found = None
    if found is None:
        raise NotFound(code="declaration_not_found")
    return found


def of_agent(ctx: Context, declaration_id: Any, *, locked: bool = False) -> e.Declaration:
    found = get(declaration_id)
    if found.container_id != ctx.container.id:
        raise NotFound(code="declaration_not_found")
    return store().declarations.locked(found.id) if locked else found


def of_client(ctx: Context, declaration_id: Any) -> e.Declaration:
    found = get(declaration_id)
    if found.client_id != ctx.container.id:
        raise NotFound(code="declaration_not_found")
    return found


def _fill(d: e.Declaration, given: dict[str, Any]) -> None:
    with refusals():
        if "direction" in given:
            d.direction = rules.direction(given["direction"])
        if "lines" in given:
            d.lines = rules.lines(given["lines"])
        for k in ("freight", "insurance", "fee"):
            if k in given:
                setattr(d, k, rules.money(given[k], k))
        if "currency" in given:
            d.currency = (rules.text(given["currency"], "currency", 3) or "TZS").upper()
        if "reference" in given:
            d.reference = rules.text(given["reference"], "reference", 60)
        if "note" in given:
            d.note = rules.text(given["note"], "note", 500)
        if "subject_type" in given:
            d.subject_type = rules.text(given["subject_type"], "subject_type", 80)
            d.subject_id = rules.text(given.get("subject_id"), "subject_id", 80)


def _step(d: e.Declaration, status: str, note: str = "") -> None:
    d.status = status
    d.steps = [*d.steps, {"status": status, "at": now().isoformat(), "note": note}]


def create(ctx: Context, given: dict[str, Any]) -> e.Declaration:
    """A draft declaration for a client (the agent's own place when none is named)."""
    client = given.get("client") or ctx.container.id
    d = e.Declaration(id=new_id(), container_id=ctx.container.id, client_id=as_uuid(client), direction="",
                      reference="", created_at=now())
    _fill(d, {"direction": None, "lines": None, **given})
    d.duties = _duties(d, required=False)
    _step(d, e.DRAFT)
    store().declarations.add(d)
    return d


def _duties(d: e.Declaration, *, required: bool) -> dict[str, str]:
    found = rules.duties(d, store().rates.of(d.container_id))
    if found is None and required:
        raise Conflict(code="tariff_rate_missing")
    return found or {}


def change(ctx: Context, declaration_id: Any, given: dict[str, Any]) -> e.Declaration:
    d = of_agent(ctx, declaration_id, locked=True)
    if d.status not in e.EDITABLE:
        raise Conflict(code="declaration_locked")
    _fill(d, given)
    d.duties = _duties(d, required=False)
    store().declarations.save(d)
    return d


def submit(ctx: Context, declaration_id: Any) -> e.Declaration:
    """Lodged with customs: the duties are worked out and kept as they stand."""
    d = of_agent(ctx, declaration_id, locked=True)
    if d.status != e.DRAFT:
        raise Conflict(code="declaration_locked")
    d.duties = _duties(d, required=True)
    _step(d, e.SUBMITTED)
    store().declarations.save(d)
    return d


def assess(ctx: Context, declaration_id: Any, entry_number: str, duties: Any = None) -> e.Declaration:
    """Customs assessed it and gave its entry number, maybe with other duties than worked out. The client owes the
    agent the duties and its fee."""
    d = of_agent(ctx, declaration_id, locked=True)
    if d.status not in (e.SUBMITTED, e.HELD):
        raise Conflict(code="declaration_locked")
    with refusals():
        d.entry_number = rules.text(entry_number, "entry_number", 40, required=True)
        if duties not in (None, ""):
            d.duties = {**d.duties, "total": str(rules.money(duties, "duties")), "assessed": "true"}
    _step(d, e.ASSESSED, d.entry_number)
    store().declarations.save(d)
    total = Decimal(d.duties.get("total") or 0)
    if total:
        settlement.owe(d.client_id, d.container_id, total, d.currency, DUTIES, source_type=DECLARATION,
                       source_id=d.id, memo=f"Duties on {d.entry_number}")
    if d.fee:
        settlement.owe(d.client_id, d.container_id, d.fee, d.currency, FEE, source_type=DECLARATION,
                       source_id=d.id, memo=f"Clearing {d.entry_number}")
    return d


def hold(ctx: Context, declaration_id: Any, reason: str) -> e.Declaration:
    """Customs stopped it (an inspection, a query)."""
    d = of_agent(ctx, declaration_id, locked=True)
    if d.status not in (e.SUBMITTED, e.ASSESSED):
        raise Conflict(code="declaration_locked")
    with refusals():
        _step(d, e.HELD, rules.text(reason, "reason", 300, required=True))
    store().declarations.save(d)
    return d


def clear(ctx: Context, declaration_id: Any, note: str = "") -> e.Declaration:
    d = of_agent(ctx, declaration_id, locked=True)
    if d.status not in (e.ASSESSED, e.HELD) or not d.entry_number:
        raise Conflict(code="declaration_locked")
    with refusals():
        _step(d, e.CLEARED, rules.text(note, "note", 300))
    store().declarations.save(d)
    ctx.emit(ev.DeclarationCleared(declaration=d.id, place=d.container_id, client=d.client_id, direction=d.direction,
                                   entry_number=d.entry_number, subject_type=d.subject_type,
                                   subject_id=d.subject_id))
    return d


def withdraw(ctx: Context, declaration_id: Any, reason: str = "") -> e.Declaration:
    """Drop a declaration before customs assessed it."""
    d = of_agent(ctx, declaration_id, locked=True)
    if d.status not in (e.DRAFT, e.SUBMITTED):
        raise Conflict(code="declaration_locked")
    with refusals():
        _step(d, e.WITHDRAWN, rules.text(reason, "reason", 300))
    store().declarations.save(d)
    return d


def listed(place: UUID, side: str, status: str, after: UUID | None, limit: int) -> list[e.Declaration]:
    if status and status not in (e.DRAFT, e.SUBMITTED, e.ASSESSED, e.CLEARED, e.HELD, e.WITHDRAWN):
        raise Invalid(fields={"status": "invalid"})
    if side == "client":
        return store().declarations.of_client(place, status, after, limit)
    return store().declarations.of_agent(place, status, after, limit)
