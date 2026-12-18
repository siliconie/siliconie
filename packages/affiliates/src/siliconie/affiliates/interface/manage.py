"""The affiliate program for a place's staff (``manage``): its terms, who is in it, what they earned, payouts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import commissions, members, payouts, programs
from ..application.ports import refusals
from . import shapes

MANAGE = ["manage"]
MANAGE_AFFILIATES = "affiliates.manage"
PERMISSIONS = [MANAGE_AFFILIATES]


@dataclass
class Nothing:
    pass


@query("affiliates.program.show", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def program_show(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The place's program, or null before it has one."""
    return {"program": shapes.program(programs.of(ctx.container.id))}


@dataclass
class ProgramFields:
    percent: str | None = None  # of what referred buyers pay for goods, after discounts, without delivery
    window_days: int | None = None  # how long a code counts after the buyer used it (1 to 365)
    hold_days: int | None = None  # how long a commission waits for returns before it may be paid (0 to 120)
    open: bool | None = None  # anyone may join; else the place approves each person
    terms: str | None = None
    active: bool | None = None


@command("affiliates.program.set", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def program_set(ctx: Context, data: ProgramFields) -> dict[str, Any]:
    """Start the place's affiliate program or change it. A new rate counts for commissions earned from now on."""
    given = {k: getattr(data, k) for k in programs.FIELDS if getattr(data, k) is not None}
    with refusals():
        return {"program": shapes.program(programs.put(ctx, given))}


@dataclass
class AffiliateFilter(Page):
    status: str = ""  # pending, approved, suspended or left; empty for all


@query("affiliates.affiliate.list", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def affiliate_list(ctx: Context, data: AffiliateFilter) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: members.listed(ctx, data.status, after, limit), data)
    found = shapes.names(a.person for a in out["items"])
    out["items"] = [{**shapes.affiliate(a, found.get(a.person, "") if a.person else ""),
                     "totals": commissions.totals(a.id)} for a in out["items"]]
    return out


@dataclass
class Decide:
    id: UUID
    status: str = ""  # approved or suspended; empty to change only the rate
    percent: str = ""  # their own rate; empty keeps it
    clear_percent: bool = False  # back to the program's rate


@command("affiliates.affiliate.decide", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def affiliate_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Approve or suspend an affiliate, or give them their own rate. A suspended affiliate earns nothing new."""
    with refusals():
        item = members.decide(ctx, data.id, data.status or None, data.percent or None, data.clear_percent)
    name = shapes.names([item.person]).get(item.person, "") if item.person else ""
    return shapes.affiliate(item, name)


@dataclass
class CommissionFilter(Page):
    affiliate: UUID | None = None
    status: str = ""  # pending, approved, rejected, reversed or paid


@query("affiliates.commission.list", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def commission_list(ctx: Context, data: CommissionFilter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: commissions.listed(ctx, data.affiliate, data.status, after, limit),
                   data, shapes.commission)


@dataclass
class Reject:
    id: UUID
    note: str = ""


@command("affiliates.commission.reject", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def commission_reject(ctx: Context, data: Reject) -> dict[str, Any]:
    """Refuse a commission not paid yet, saying why. The affiliate sees the reason."""
    with refusals():
        return shapes.commission(commissions.reject(ctx, data.id, data.note))


@dataclass
class Pay:
    affiliate: UUID
    currency: str
    method: str  # cash, bank, mobile_money or other
    reference: str = ""
    note: str = ""


@command("affiliates.payout.record", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def payout_record(ctx: Context, data: Pay) -> dict[str, Any]:
    """Record that the place paid an affiliate everything ready in a currency. Every such commission, and any
    adjustment for refunds after an earlier payout, goes with it."""
    with refusals():
        return shapes.payout(payouts.record(ctx, data.affiliate, data.currency, data.method, data.reference,
                                            data.note))


@dataclass
class PayoutFilter(Page):
    affiliate: UUID | None = None


@query("affiliates.payout.list", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def payout_list(ctx: Context, data: PayoutFilter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: payouts.listed(ctx, data.affiliate, after, limit), data,
                   shapes.payout)


OPERATIONS = [program_show, program_set, affiliate_list, affiliate_decide, commission_list, commission_reject,
              payout_record, payout_list]
