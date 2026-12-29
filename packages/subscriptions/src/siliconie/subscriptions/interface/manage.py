"""Subscriptions for a place's administrators (``manage``): its plans, their categories and parameters, its
subscribers and what they bring, what may be done to one subscription, and codes that give a plan."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import codes, managing, plans
from ..application.plans import UNSET
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ = "subscriptions.read"
MANAGE_PERMISSION = "subscriptions.manage"
PERMISSIONS = [READ, MANAGE_PERMISSION]

PLAN_FIELDS = ("name", "price", "interval", "every", "trial_days", "description", "features", "benefits",
               "labels", "badge", "kind", "position", "visibility")


def _given(data: Any, names: tuple[str, ...]) -> dict[str, Any]:
    return {k: (UNSET if getattr(data, k) is None else getattr(data, k)) for k in names}


def _plan(p: e.Plan) -> dict[str, Any]:
    return shapes.plan(p, plans.parameters(p.id))


# -- categories ---------------------------------------------------------------

@dataclass
class Archived:
    archived: bool = False  # include archived ones


@query("subscriptions.category.list", permission=READ, audiences=MANAGE)
def category_list(ctx: Context, data: Archived) -> dict[str, Any]:
    """The place's plan categories, in order."""
    return {"items": [shapes.category(c) for c in plans.categories(ctx, data.archived)]}


@dataclass
class NewCategory:
    code: str  # such as "membership": lowercase letters, digits, - and _
    name: str
    description: str = ""
    position: int = 0


@command("subscriptions.category.create", permission=MANAGE_PERMISSION, audiences=MANAGE)
def category_create(ctx: Context, data: NewCategory) -> dict[str, Any]:
    """Make a category to group plans in, such as Membership or Classes."""
    return shapes.category(plans.create_category(ctx, data.code, data.name, description=data.description,
                                                 position=data.position))


@dataclass
class CategoryChange:
    id: UUID
    name: str | None = None
    description: str | None = None
    position: int | None = None
    status: str | None = None  # active, or archived to hide it and its plans' grouping


@command("subscriptions.category.update", permission=MANAGE_PERMISSION, audiences=MANAGE)
def category_update(ctx: Context, data: CategoryChange) -> dict[str, Any]:
    """Change, archive or restore a category."""
    return shapes.category(plans.change_category(ctx, data.id, **_given(data, ("name", "description", "position",
                                                                             "status"))))


# -- plans --------------------------------------------------------------------

@query("subscriptions.plan.list", permission=READ, audiences=MANAGE)
def plan_list(ctx: Context, data: Archived) -> dict[str, Any]:
    """The place's plans, in order, with their parameters."""
    return {"items": [_plan(p) for p in plans.plans(ctx, data.archived)]}


@dataclass
class ById:
    id: UUID


@query("subscriptions.plan.show", permission=READ, audiences=MANAGE)
def plan_show(ctx: Context, data: ById) -> dict[str, Any]:
    return _plan(plans.plan(ctx, data.id))


@dataclass
class NewPlan:
    code: str  # unique in the place, such as "basic"
    name: str
    price: str  # each period; "0" for a free plan
    currency: str = ""  # empty: the place's payments.currency. It never changes.
    interval: str = "month"  # day, week, month or year
    every: int = 1  # a period is this many intervals, such as 3 months
    trial_days: int = 0  # a first trial, once per person
    description: str = ""
    features: list[str] = field(default_factory=list)  # what you get: "5 templates"
    benefits: list[str] = field(default_factory=list)  # why it matters
    category: UUID | None = None
    labels: list[str] = field(default_factory=list)  # recommended, featured, popular, best_value, new, limited,
    #                                                  enterprise or free; at most 4
    badge: str = ""  # words for the label, such as "Best for schools"
    kind: str = ""  # a tag other packages ask for, such as gateway_api
    position: int = 0
    visibility: str = "members"  # members: only the place's members; public: anyone; code: only with a code


@command("subscriptions.plan.create", permission=MANAGE_PERMISSION, audiences=MANAGE)
def plan_create(ctx: Context, data: NewPlan) -> dict[str, Any]:
    """Make a plan people subscribe to."""
    extra = {k: getattr(data, k) for k in PLAN_FIELDS if k not in ("name", "price")}
    return _plan(plans.create_plan(ctx, data.code, data.name, data.price, currency=data.currency,
                                   category_id=data.category, **extra))


@dataclass
class PlanChange:
    id: UUID
    name: str | None = None
    price: str | None = None  # charged from each subscriber's next period
    interval: str | None = None
    every: int | None = None
    trial_days: int | None = None
    description: str | None = None
    features: list[str] | None = None
    benefits: list[str] | None = None
    category: UUID | None = None
    labels: list[str] | None = None
    badge: str | None = None
    kind: str | None = None
    position: int | None = None
    visibility: str | None = None
    clear: list[str] | None = None  # ["category"]: take the plan out of its category


@command("subscriptions.plan.update", permission=MANAGE_PERMISSION, audiences=MANAGE)
def plan_update(ctx: Context, data: PlanChange) -> dict[str, Any]:
    """Change a plan. Its subscribers keep the parameters they started with."""
    changes = _given(data, PLAN_FIELDS)
    changes["category_id"] = UNSET if data.category is None else data.category
    if "category" in (data.clear or []):
        changes["category_id"] = None
    return _plan(plans.change_plan(ctx, data.id, **changes))


@command("subscriptions.plan.archive", permission=MANAGE_PERMISSION, audiences=MANAGE)
def plan_archive(ctx: Context, data: ById) -> dict[str, Any]:
    """Stop new subscriptions to a plan. Those running go on."""
    return _plan(plans.set_plan_status(ctx, data.id, e.ARCHIVED))


@command("subscriptions.plan.restore", permission=MANAGE_PERMISSION, audiences=MANAGE)
def plan_restore(ctx: Context, data: ById) -> dict[str, Any]:
    return _plan(plans.set_plan_status(ctx, data.id, e.ACTIVE))


@dataclass
class NewParameter:
    plan: UUID
    key: str  # such as api_calls: lowercase, for code
    name: str
    value_type: str = "number"  # number (counted), boolean or text
    limit: Any = None  # a number's cap (none: unlimited), true or false, or a text
    unit: str = ""
    description: str = ""
    enforcement: str = "hard"  # hard: refuse past the limit; soft: allow and say so
    reset: str = "never"  # never, or period: back to 0 each period (numbers only)
    position: int = 0


@command("subscriptions.parameter.add", permission=MANAGE_PERMISSION, audiences=MANAGE)
def parameter_add(ctx: Context, data: NewParameter) -> dict[str, Any]:
    """Add a limit or an entitlement to a plan. Only new subscribers get it."""
    return shapes.parameter(plans.add_parameter(ctx, data.plan, data.key, data.name, value_type=data.value_type,
                                                limit=data.limit, unit=data.unit, description=data.description,
                                                enforcement=data.enforcement, reset=data.reset,
                                                position=data.position))


@dataclass
class ParameterChange:
    plan: UUID
    key: str
    name: str | None = None
    value_type: str | None = None
    limit: Any = None
    unit: str | None = None
    description: str | None = None
    enforcement: str | None = None
    reset: str | None = None
    position: int | None = None
    clear: list[str] | None = None  # ["limit"]: no limit


@command("subscriptions.parameter.update", permission=MANAGE_PERMISSION, audiences=MANAGE)
def parameter_update(ctx: Context, data: ParameterChange) -> dict[str, Any]:
    """Change a plan's parameter, for new subscribers."""
    changes = _given(data, ("name", "value_type", "limit", "unit", "description", "enforcement", "reset",
                            "position"))
    if "limit" in (data.clear or []):
        changes["limit"] = None
    return shapes.parameter(plans.change_parameter(ctx, data.plan, data.key, **changes))


@dataclass
class ParameterKey:
    plan: UUID
    key: str


@command("subscriptions.parameter.remove", permission=MANAGE_PERMISSION, audiences=MANAGE)
def parameter_remove(ctx: Context, data: ParameterKey) -> dict[str, Any]:
    """Take a parameter off a plan. Subscribers who have it keep it."""
    plans.remove_parameter(ctx, data.plan, data.key)
    return {"removed": True}


# -- subscribers --------------------------------------------------------------

@query("subscriptions.overview", permission=READ, audiences=MANAGE)
def overview(ctx: Context) -> dict[str, Any]:
    """Each plan with its subscribers by status and what it brings, and totals by currency."""
    return shapes.overview(managing.overview(ctx.container.id))


@dataclass
class Days:
    days: int = 30


@query("subscriptions.revenue", permission=READ, audiences=MANAGE)
def revenue(ctx: Context, data: Days) -> dict[str, Any]:
    """What charges brought over the last ``days`` (1 to 366): in all, by plan, by category and by day."""
    from siliconie.kernel import Invalid

    if not 1 <= data.days <= 366:
        raise Invalid(fields={"days": "out_of_range"})
    return shapes.revenue(managing.revenue(ctx.container.id, data.days))


@dataclass
class Subscribers(Page):
    plan: UUID | None = None
    status: str = ""  # trialing, active, past_due or canceled
    person: UUID | None = None


@query("subscriptions.subscriber.list", permission=READ, audiences=MANAGE)
def subscriber_list(ctx: Context, data: Subscribers) -> dict[str, Any]:
    """The subscriptions to the place's plans, newest first."""
    from ..application.ports import store

    return page_of(ctx, lambda before, limit: store().subscriptions.page(
        ctx.container.id, before, limit, plan_id=data.plan, status=data.status or None, person=data.person),
        data, lambda s: shapes.row(managing.rows([s])[0]))


@query("subscriptions.subscription.show", permission=READ, audiences=MANAGE)
def subscription_show(ctx: Context, data: ById) -> dict[str, Any]:
    """One subscription: its charges, usage, the subscriber's credit, and what managers did to it."""
    return shapes.detail(managing.detail(managing.subscription(ctx, data.id)))


@dataclass
class Cancel:
    id: UUID
    at_period_end: bool = False  # let it end with its paid period instead of now
    reason: str = ""


@command("subscriptions.subscription.cancel", permission=MANAGE_PERMISSION, audiences=MANAGE)
def subscription_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    """End a subscription now, or when its paid period ends. Nothing is given back."""
    return shapes.subscription(managing.cancel(ctx, data.id, reason=data.reason, at_period_end=data.at_period_end))


@dataclass
class Reason:
    id: UUID
    reason: str = ""


@command("subscriptions.subscription.resume", permission=MANAGE_PERMISSION, audiences=MANAGE)
def subscription_resume(ctx: Context, data: Reason) -> dict[str, Any]:
    """Take back an end at the period's end: it renews again."""
    return shapes.subscription(managing.resume(ctx, data.id, reason=data.reason))


@dataclass
class Grant:
    id: UUID
    days: int  # 1 to 365
    reason: str = ""


@command("subscriptions.subscription.grant", permission=MANAGE_PERMISSION, audiences=MANAGE)
def subscription_grant(ctx: Context, data: Grant) -> dict[str, Any]:
    """Give days without charge: a later period end, or for one past due, a later next try."""
    return shapes.subscription(managing.grant(ctx, data.id, data.days, reason=data.reason))


@command("subscriptions.subscription.retry", permission=MANAGE_PERMISSION, audiences=MANAGE)
def subscription_retry(ctx: Context, data: Reason) -> dict[str, Any]:
    """Charge a past-due subscription from its subscriber's credit now."""
    done = managing.retry(ctx, data.id, reason=data.reason)
    return {"outcome": done["outcome"], "subscription": shapes.subscription(done["subscription"])}


@dataclass
class Note:
    id: UUID
    note: str


@command("subscriptions.subscription.note", permission=MANAGE_PERMISSION, audiences=MANAGE)
def subscription_note(ctx: Context, data: Note) -> dict[str, Any]:
    """Keep a note in a subscription's history."""
    return shapes.subscription(managing.note(ctx, data.id, data.note))


@dataclass
class Person:
    person: UUID


@query("subscriptions.person.show", permission=READ, audiences=MANAGE)
def person_show(ctx: Context, data: Person) -> dict[str, Any]:
    """Someone's subscriptions here, and their credit."""
    from ..application.ports import store

    subs = store().subscriptions.of_person(data.person, ctx.container.id)
    credit = [(c, b) for place, c, b in store().credit.balances_of(data.person) if place == ctx.container.id]
    return {"person": data.person, "subscriptions": [shapes.row(r) for r in managing.rows(subs)],
            "credit": [{"currency": c, "balance": shapes.money(b)} for c, b in credit]}


@dataclass
class GiveCredit:
    person: UUID
    amount: str
    reason: str
    currency: str = ""


@command("subscriptions.credit.give", permission=MANAGE_PERMISSION, audiences=MANAGE)
def credit_give(ctx: Context, data: GiveCredit) -> dict[str, Any]:
    """Give someone credit here without payment, such as to make up for a problem. What they have past due is
    charged from it."""
    balance = managing.give_credit(ctx, data.person, data.amount, data.currency, data.reason)
    return {"person": data.person, "balance": shapes.money(balance)}


# -- codes --------------------------------------------------------------------

@query("subscriptions.code.list", permission=READ, audiences=MANAGE)
def code_list(ctx: Context, data: Page) -> dict[str, Any]:
    return page_of(ctx, lambda before, limit: codes.listing(ctx, before, limit), data, shapes.code)


@dataclass
class NewCode:
    code: str  # what people type: 4 to 40 capital letters, digits and -
    plan: UUID
    ends_on: date  # the plan it gives ends on this day
    starts_on: date | None = None
    max_uses: int | None = None  # empty: no limit
    note: str = ""


@command("subscriptions.code.create", permission=MANAGE_PERMISSION, audiences=MANAGE)
def code_create(ctx: Context, data: NewCode) -> dict[str, Any]:
    """Make a code that gives a plan without charge until ``ends_on``, such as for a training."""
    return shapes.code(codes.create(ctx, data.code, data.plan, data.ends_on, starts_on=data.starts_on,
                                    max_uses=data.max_uses, note=data.note))


@dataclass
class CodeChange:
    id: UUID
    active: bool | None = None
    ends_on: date | None = None
    max_uses: int | None = None
    note: str | None = None
    clear: list[str] | None = None  # ["max_uses"]: no limit


@command("subscriptions.code.update", permission=MANAGE_PERMISSION, audiences=MANAGE)
def code_update(ctx: Context, data: CodeChange) -> dict[str, Any]:
    """Pause or resume a code, or change its end, uses or note."""
    changes = _given(data, ("active", "ends_on", "max_uses", "note"))
    if "max_uses" in (data.clear or []):
        changes["max_uses"] = None
    return shapes.code(codes.change(ctx, data.id, **changes))


OPERATIONS = [category_list, category_create, category_update, plan_list, plan_show, plan_create, plan_update,
              plan_archive, plan_restore, parameter_add, parameter_update, parameter_remove, overview, revenue,
              subscriber_list, subscription_show, subscription_cancel, subscription_resume, subscription_grant,
              subscription_retry, subscription_note, person_show, credit_give, code_list, code_create, code_update]
