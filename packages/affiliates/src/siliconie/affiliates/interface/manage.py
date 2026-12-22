"""The affiliate program for a place's staff (``manage``): its terms, who is in it, what they earned, payouts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import commissions, fees, members, payouts, programs
from ..application.ports import refusals, store
from . import shapes

MANAGE = ["manage", "platform"]  # platform: staff run the platform's own program, at its root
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
    on_fees: bool | None = None  # the platform's root only: earn on its fees from places people the code brought made
    earn_days: int | None = None  # on fee programs: how long a referred place earns its affiliate (1 to 1825)
    to_wallet: bool | None = None  # pay commissions into affiliates' wallets as soon as they may be paid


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
    out = page_of(ctx, lambda after, limit: commissions.listed(ctx, data.affiliate, data.status, after, limit), data)
    out["items"] = shapes.commissions(out["items"])
    return out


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
    method: str  # cash, bank, mobile_money, wallet (paid into their wallet now) or other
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


@dataclass
class PlaceFilter(Page):
    affiliate: UUID | None = None


@query("affiliates.place.list", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def place_list(ctx: Context, data: PlaceFilter) -> dict[str, Any]:
    """On the platform's fee program: the places (businesses) affiliates referred, and until when they earn."""
    out = page_of(ctx, lambda after, limit: store().referrals.places(ctx.container.id, data.affiliate, after,
                                                                    limit), data)
    out["items"] = shapes.referred_places(out["items"])
    return out


@dataclass
class Refer:
    place: UUID  # a place directly under the platform
    code: str  # the affiliate's code


@command("affiliates.place.refer", permission=MANAGE_AFFILIATES, audiences=MANAGE)
def place_refer(ctx: Context, data: Refer) -> dict[str, Any]:
    """On the platform's fee program: say which affiliate referred a place, such as one that signed up without the
    link. It earns them from now on, for the program's earn_days, instead of whoever referred it before."""
    with refusals():
        return shapes.referred_places([fees.refer(ctx, data.place, data.code)])[0]


OPERATIONS = [program_show, program_set, affiliate_list, affiliate_decide, commission_list, commission_reject,
              payout_record, payout_list, place_list, place_refer]
