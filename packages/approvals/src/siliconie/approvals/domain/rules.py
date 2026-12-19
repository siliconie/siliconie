"""Approvals' rules, free of storage."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

_ROLE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,99}$")
MOST = Decimal("1e20")
DEFAULT = [e.Step(title="Approval", roles=["owner", "manager"])]


def text(value: Any, field: str, most: int, *, required: bool = False) -> str:
    found = str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def amount(value: Any, field: str) -> Decimal:
    try:
        found = Decimal(str(value).strip()) if not isinstance(value, bool) else None
    except InvalidOperation:
        found = None
    if found is None or not found.is_finite() or not 0 <= found <= MOST or found != round(found, 2):
        raise Rejected(field, "invalid_approval_amount")
    return round(found, 2)


def currency(value: Any, *, required: bool) -> str:
    found = str(value or "").strip().upper()
    if not found and not required:
        return ""
    if not re.fullmatch(r"[A-Z]{3}", found):
        raise Rejected("currency", "invalid_approval_currency")
    return found


# -- flows ----------------------------------------------------------------------------------------------------------
def steps(value: Any) -> list[e.Step]:
    """Steps as a place wrote them: ``{"title", "roles", "people", "needed", "above"}`` each."""
    if not isinstance(value, list):
        raise Rejected("steps", "invalid_approval_step")
    if len(value) > e.MAX_STEPS:
        raise Rejected("steps", "too_many")
    return [_step(given, f"steps.{n}") for n, given in enumerate(value, start=1)]


def _step(given: Any, at: str) -> e.Step:
    if not isinstance(given, Mapping) or set(given) - {"title", "roles", "people", "needed", "above"}:
        raise Rejected(at, "invalid_approval_step")
    roles, people = given.get("roles") or [], given.get("people") or []
    if not isinstance(roles, list) or not all(isinstance(r, str) and _ROLE.match(r) for r in roles):
        raise Rejected(f"{at}.roles", "invalid_approval_role")
    if not isinstance(people, list):
        raise Rejected(f"{at}.people", "invalid_approval_person")
    try:
        named = list(dict.fromkeys(UUID(str(p)) for p in people))
    except ValueError:
        raise Rejected(f"{at}.people", "invalid_approval_person") from None
    if len(roles) > e.MAX_ROLES or len(named) > e.MAX_PEOPLE:
        raise Rejected(at, "too_many")
    if not roles and not named:
        raise Rejected(at, "approval_step_names_nobody")
    needed = given.get("needed", 1)
    if isinstance(needed, bool) or not isinstance(needed, int) or not 1 <= needed <= e.MAX_NEEDED:
        raise Rejected(f"{at}.needed", "out_of_range")
    if not roles and needed > len(named):
        raise Rejected(f"{at}.needed", "approval_needs_more_people")
    above = given.get("above")
    return e.Step(title=text(given.get("title"), f"{at}.title", 120, required=True), roles=list(dict.fromkeys(roles)),
                  people=named, needed=needed, above=None if above in (None, "") else amount(above, f"{at}.above"))


def reaching(flows: Mapping[UUID, e.Flow], places: Sequence[UUID]) -> e.Flow | None:
    """The flow that counts in the last of ``places`` (outermost first): the outermost fixed one, else the
    nearest."""
    found = [flows[p] for p in places if p in flows]
    return next((f for f in found if f.fixed), found[-1] if found else None)


def needed_steps(flow: e.Flow | None, total: Decimal | None, in_currency: str) -> list[e.Step]:
    """The steps a request goes through. An amount that cannot be compared needs every step."""
    if flow is None:
        return deepcopy(DEFAULT)
    comparable = total is not None and in_currency == flow.currency
    return [deepcopy(s) for s in flow.steps if s.above is None or not comparable or total > s.above]


# -- deciding -------------------------------------------------------------------------------------------------------
def named(step: e.Step, person: UUID, roles: Iterable[str]) -> bool:
    return person in step.people or bool(set(step.roles) & set(roles))


def may_decide(request: e.Request, person: UUID, roles: Iterable[str], decided: Iterable[e.Decision]) -> None:
    if request.status != e.WAITING or request.step is None:
        raise Refused("approval_finished")
    if any(d.person_id == person for d in decided):
        raise Refused("approval_decided_once")
    if person in request.barred or person == request.asked_by:
        raise Refused("approval_own_work")
    if not named(request.step, person, roles):
        raise Refused("approval_not_yours")


def after_approval(request: e.Request, decided: Iterable[e.Decision]) -> bool:
    """Move on once enough people agreed at the current step; whether the request moved."""
    step = request.step
    assert step is not None
    if sum(1 for d in decided if d.step == request.current and d.answer == e.APPROVE) < step.needed:
        return False
    request.current += 1
    if request.current >= len(request.steps):
        request.status = e.APPROVED
    return True
