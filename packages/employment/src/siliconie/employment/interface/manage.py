"""A place's staff, for its HR people (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, Forbidden, Page, allowed, command, page_of, query

from ..application import papers, staff
from ..application.ports import refusals, store, today
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, PRIVATE, CONFIGURE = "employment.read", "employment.manage", "employment.private", \
    "employment.configure"
PERMISSIONS = [READ, WRITE, PRIVATE, CONFIGURE]


def _given(data: Any, leave: tuple[str, ...] = ("id",)) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name not in leave and (v := getattr(data, f.name)) is not None}


def _private(ctx: Context, data: Any) -> None:
    if any(getattr(data, k, None) is not None for k in staff.PRIVATE) and not allowed(ctx, PRIVATE):
        raise Forbidden(code="private_details")


@dataclass
class One:
    id: UUID


# -- staff records --------------------------------------------------------------------------------------------------
@dataclass
class StaffFilter(Page):
    status: str = ""  # active or left
    text: str = ""  # in the name, staff number or work email


@query("employment.employee.list", permission=READ, audiences=MANAGE)
def employee_list(ctx: Context, data: StaffFilter) -> dict[str, Any]:
    with refusals():
        if data.status and data.status not in (e.ACTIVE, e.LEFT):
            raise Rejected("status", "invalid_staff_status")
        text = rules.text(data.text, "text", 100)
    people = []
    if text:
        named = identity.actors(store().employees.people_of(ctx.container.id))
        people = [k for k, a in named.items() if text.lower() in a.display_name.lower()]
    out = page_of(ctx, lambda after, limit: store().employees.page(ctx.container.id, after, limit, status=data.status,
                                                                   text=text, people=people), data, lambda x: x)
    return {**out, "items": shapes.employees(out["items"])}


@query("employment.employee.show", permission=READ, audiences=MANAGE)
def employee_show(ctx: Context, data: One) -> dict[str, Any]:
    """A staff record, its employments, contracts and history; private details and warnings with
    ``employment.private``."""
    with refusals():
        return shapes.record(staff.employee(ctx, data.id), private=allowed(ctx, PRIVATE))


@dataclass
class Details:
    work_email: str | None = None
    work_phone: str | None = None
    birth_day: date | None = None  # private
    national_id: str | None = None  # private
    emergency_name: str | None = None  # private
    emergency_phone: str | None = None  # private
    note: str | None = None


@dataclass(kw_only=True)
class UpdateEmployee(Details):
    id: UUID
    number: str | None = None


@command("employment.employee.update", permission=WRITE, audiences=MANAGE)
def employee_update(ctx: Context, data: UpdateEmployee) -> dict[str, Any]:
    _private(ctx, data)
    with refusals():
        return shapes.record(staff.update(ctx, data.id, _given(data)), private=allowed(ctx, PRIVATE))


@dataclass(kw_only=True)
class Hire(Details):
    person: UUID
    position: UUID  # an open position here with a free seat
    start_on: date | None = None  # today unless said
    manager: UUID | None = None  # whoever holds the position it reports to, where there is one, unless said
    type: str = "full_time"  # full_time, part_time, contract, casual or intern
    arrangement: str = "onsite"  # onsite, remote or hybrid
    number: str | None = None  # their staff number; the next one unless said
    contract: dict[str, Any] | None = None  # a first contract: kind, title, terms, end_on, signed_on, activate


@command("employment.hire", permission=WRITE, audiences=MANAGE)
def hire(ctx: Context, data: Hire) -> dict[str, Any]:
    """Take a person on in a position. The position's roles are given as by the caller, so nobody gives a role
    above their own; they become a member of the place if they were not one."""
    _private(ctx, data)
    with refusals():
        x, m = staff.hire(ctx, _given(data, ("contract",)))
        if data.contract:
            papers.add(ctx, m.id, dict(data.contract))
        return shapes.record(x, private=allowed(ctx, PRIVATE))


# -- employments ----------------------------------------------------------------------------------------------------
@dataclass
class Move:
    id: UUID
    position: UUID
    manager: UUID | None = None
    on: date | None = None
    note: str = ""


@command("employment.employment.move", permission=WRITE, audiences=MANAGE)
def employment_move(ctx: Context, data: Move) -> dict[str, Any]:
    """Into another position here: roles the new one does not grant are taken back, and its own given."""
    given = _given(data)
    with refusals():
        return shapes.employments([staff.move(ctx, data.id, given)])[0]


@dataclass(kw_only=True)
class ChangeEmployment:
    id: UUID
    manager: UUID | None = None
    no_manager: bool = False
    type: str | None = None
    arrangement: str | None = None
    note: str = ""


@command("employment.employment.update", permission=WRITE, audiences=MANAGE)
def employment_update(ctx: Context, data: ChangeEmployment) -> dict[str, Any]:
    given = _given(data, ("id", "no_manager"))
    if data.no_manager:
        given["manager"] = None
    with refusals():
        return shapes.employments([staff.change(ctx, data.id, given)])[0]


@dataclass
class Why:
    id: UUID
    note: str = ""


@command("employment.employment.suspend", permission=WRITE, audiences=MANAGE)
def employment_suspend(ctx: Context, data: Why) -> dict[str, Any]:
    """Keep the seat, take its roles back; say why."""
    with refusals():
        return shapes.employments([staff.suspend(ctx, data.id, data.note)])[0]


@command("employment.employment.reactivate", permission=WRITE, audiences=MANAGE)
def employment_reactivate(ctx: Context, data: Why) -> dict[str, Any]:
    with refusals():
        return shapes.employments([staff.reactivate(ctx, data.id, data.note)])[0]


@dataclass
class End:
    id: UUID
    reason: str  # resigned, dismissed, redundant, contract_ended, retired, died or other
    end_on: date | None = None  # today unless said
    note: str = ""


@command("employment.employment.end", permission=WRITE, audiences=MANAGE)
def employment_end(ctx: Context, data: End) -> dict[str, Any]:
    with refusals():
        return shapes.employments([staff.end(ctx, data.id, _given(data))])[0]


@dataclass
class Position:
    position: UUID


@command("employment.roles.sync", permission=WRITE, audiences=MANAGE)
def roles_sync(ctx: Context, data: Position) -> dict[str, Any]:
    """Give a position's holders the roles it grants that they lack, as the caller. Roles a position no longer
    grants are taken back on their own."""
    with refusals():
        return {"given": staff.sync(ctx, data.position)}


@dataclass
class TeamOf:
    manager: UUID


@query("employment.team.list", permission=READ, audiences=MANAGE)
def team_list(ctx: Context, data: TeamOf) -> dict[str, Any]:
    """Who a person manages here."""
    found = store().employments.managed_by(ctx.container.id, data.manager)
    return {"items": shapes.employments(found)}


# -- contracts ------------------------------------------------------------------------------------------------------
@dataclass
class ContractFilter:
    ending_within_days: int = 30


@query("employment.contract.ending", permission=READ, audiences=MANAGE)
def contract_ending(ctx: Context, data: ContractFilter) -> dict[str, Any]:
    """Active contracts that end within so many days (or already have)."""
    days = max(0, min(data.ending_within_days, 3650))
    found = store().contracts.ending(ctx.container.id, today() + timedelta(days=days))
    shown = shapes.contracts(found)
    ms = {m.id: m for m in (store().employments.get(c.employment_id) for c in found) if m}
    people = {x.id: x for x in store().employees.many({m.employee_id for m in ms.values()})}
    who = shapes.names(x.person_id for x in people.values())
    for c, s in zip(found, shown):
        x = people.get(ms[c.employment_id].employee_id)
        s.update({"employee": x.id if x else None, "name": who.get(x.person_id, "") if x else ""})
    return {"items": shown}


@dataclass
class ContractDetails:
    kind: str | None = None  # permanent, fixed_term, probation, internship or consultancy
    title: str | None = None
    terms: str | None = None
    start_on: date | None = None
    end_on: date | None = None  # needed for fixed_term
    signed_on: date | None = None


@dataclass(kw_only=True)
class AddContract(ContractDetails):
    employment: UUID
    activate: bool = False  # take effect now, ending any earlier active one


@command("employment.contract.add", permission=WRITE, audiences=MANAGE)
def contract_add(ctx: Context, data: AddContract) -> dict[str, Any]:
    with refusals():
        return shapes.contracts([papers.add(ctx, data.employment, _given(data, ("employment",)))])[0]


@dataclass(kw_only=True)
class UpdateContract(ContractDetails):
    id: UUID


@command("employment.contract.update", permission=WRITE, audiences=MANAGE)
def contract_update(ctx: Context, data: UpdateContract) -> dict[str, Any]:
    """Only while it is a draft."""
    with refusals():
        return shapes.contracts([papers.change(ctx, data.id, _given(data))])[0]


@command("employment.contract.activate", permission=WRITE, audiences=MANAGE)
def contract_activate(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.contracts([papers.activate(ctx, data.id)])[0]


@dataclass
class EndContract:
    id: UUID
    end_on: date | None = None


@command("employment.contract.end", permission=WRITE, audiences=MANAGE)
def contract_end(ctx: Context, data: EndContract) -> dict[str, Any]:
    """End an active contract early, or cancel a draft."""
    with refusals():
        return shapes.contracts([papers.finish(ctx, data.id, data.end_on)])[0]


# -- warnings -------------------------------------------------------------------------------------------------------
@dataclass
class Issue:
    employee: UUID
    level: str  # verbal, written or final
    reason: str
    issued_on: date | None = None
    expires_on: date | None = None


@command("employment.warning.issue", permission=PRIVATE, audiences=MANAGE)
def warning_issue(ctx: Context, data: Issue) -> dict[str, Any]:
    """A disciplinary warning; the employee is told, and can read and acknowledge it."""
    with refusals():
        return shapes.warnings([papers.issue(ctx, data.employee, _given(data, ("employee",)))])[0]


@command("employment.warning.withdraw", permission=PRIVATE, audiences=MANAGE)
def warning_withdraw(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.warnings([papers.withdraw(ctx, data.id)])[0]


OPERATIONS = [employee_list, employee_show, employee_update, hire, employment_move, employment_update,
              employment_suspend, employment_reactivate, employment_end, roles_sync, team_list, contract_ending,
              contract_add, contract_update, contract_activate, contract_end, warning_issue, warning_withdraw]
