"""Pay For Me's operations.

- For people signed in (the ``member`` audience, at the platform's root): start a request from a payment link,
  open a share of someone's request, see and cancel your own, and contribute as yourself.
- For anyone with a request's address (no sign-in, limited per address): see it, contribute, and see how a
  contribution went.
- For the place (``manage``): see its requests and who paid, and retry a refund that failed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, Page, command, page_of, query
from siliconie.kernel.isolation import system_context

from ..application import pfm
from ..application.ports import store
from ..domain.pfm import Request
from . import shapes
from .manage import MANAGE, MANAGE_PERMISSION, READ
from .public import LOOK_LIMIT, PAY, PAY_LIMIT

MEMBER = ["member"]
ASK = "paylink.pfm.ask"
EXPIRE = "paylink.pfm.expire"
BASE = "paylink.pfm_public_url"


def _base(container_id: UUID) -> str:
    with system_context(container_id) as there:
        return str(there.settings(BASE) or "")


def _parent_slug(r: Request) -> str:
    parent = store().requests.get(r.parent_id) if r.parent_id else None
    return parent.slug if parent else ""


def _full(r: Request) -> dict[str, Any]:
    return shapes.request(r, pfm.reserved(r), store().contributions.of_request(r.id), _base(r.container_id),
                          _parent_slug(r))


# -- people signed in ------------------------------------------------------------

@dataclass
class Start:
    link: str  # the payment link's slug
    amount: str | None = None  # for an open link: the goal, within the link's limits
    message: str = ""  # shown on the request's page
    hours: int | None = None  # how long it stays open; empty: the place's default
    show_contributors: bool = True  # show contributors' names on the public page
    limits: dict = field(default_factory=dict)  # stricter limits, when the place allows them


@command("paylink.pfm.start", permission=ASK, audiences=MEMBER, limits=(Limit(10, 3600),))
def start(ctx: Context, data: Start) -> dict[str, Any]:
    """Ask others to pay a payment link for you. Share the answer's ``url``; it is open until ``expires_at``."""
    return _full(pfm.start(ctx, data.link, amount=data.amount, message=data.message, hours=data.hours,
                           show_contributors=data.show_contributors, limits=data.limits or None))


@dataclass
class Share:
    slug: str  # the request to share
    amount: str  # the part of its goal this share covers
    message: str = ""
    hours: int | None = None


@command("paylink.pfm.share", permission=ASK, audiences=MEMBER, limits=(Limit(10, 3600),))
def share(ctx: Context, data: Share) -> dict[str, Any]:
    """Cover part of someone's request by asking others in turn: a share is a request of its own, which closes
    before the one it shares. Once funded, it counts as one contribution there."""
    return _full(pfm.share(ctx, data.slug, data.amount, message=data.message, hours=data.hours))


@dataclass
class Mine(Page):
    state: str | None = None


@query("paylink.pfm.mine", permission=ASK, audiences=MEMBER)
def mine(ctx: Context, data: Mine) -> dict[str, Any]:
    """Your requests and shares, newest first."""
    return page_of(ctx, lambda before, limit: store().requests.page(before, limit, requester=ctx.actor.id,
                                                                     state=data.state), data,
                   lambda r: shapes.request_summary(r, _base(r.container_id)))


@dataclass
class One:
    slug: str


@query("paylink.pfm.show", permission=ASK, audiences=MEMBER)
def show(ctx: Context, data: One) -> dict[str, Any]:
    """One of your requests, with everyone who paid."""
    return _full(pfm.mine(ctx, data.slug))


@command("paylink.pfm.cancel", permission=ASK, audiences=MEMBER)
def cancel(ctx: Context, data: One) -> dict[str, Any]:
    """Call off one of your requests while it is open: everyone who paid is refunded."""
    return _full(pfm.cancel(ctx, data.slug))


@dataclass
class Contribute:
    slug: str
    phone: str  # the mobile number that pays: the payer confirms on it
    amount: str
    network: str = ""
    name: str = ""
    message: str = ""
    anonymous: bool = False  # hide your name on the public page
    method: str = ""  # "card" to pay by card on the provider's page (``phone`` is then an email or phone)
    payer: dict = field(default_factory=dict)  # for a card: name, email, phone, address, city, region, country
    return_url: str = ""  # where the card page sends the payer back to


@command("paylink.pfm.contribute", permission=ASK, audiences=MEMBER, limits=PAY_LIMIT)
def contribute(ctx: Context, data: Contribute) -> dict[str, Any]:
    """Pay towards a request as yourself, also where guests may not."""
    return shapes.for_contributor(*pfm.contribute(
        data.slug, data.phone, data.amount, network=data.network, name=data.name, message=data.message,
        anonymous=data.anonymous, person=ctx.actor.id if ctx.actor.is_a("person") else None,
        method=data.method, payer=data.payer, return_url=data.return_url))


# -- anyone with the address ---------------------------------------------------

@query("paylink.pfm.public.show", permission=PAY, anonymous=True, limits=LOOK_LIMIT)
def public_show(ctx: Context, data: One) -> dict[str, Any]:
    """A request's page: its goal, what came in, and who chipped in (unless they hid their name)."""
    r = pfm.by_slug(data.slug)
    yours = ctx.actor is not None and r.requester is not None and ctx.actor.id == r.requester
    return shapes.public_request(r, pfm.reserved(r), store().contributions.of_request(r.id), ctx.now,
                                 _parent_slug(r), store().requests.shares_of(r.id), yours)


@command("paylink.pfm.public.contribute", permission=PAY, anonymous=True, limits=PAY_LIMIT)
def public_contribute(ctx: Context, data: Contribute) -> dict[str, Any]:
    """Pay towards a request without signing in, where the place allows guests. Keep the answer's id."""
    return shapes.for_contributor(*pfm.contribute(data.slug, data.phone, data.amount, network=data.network,
                                                  name=data.name, message=data.message, anonymous=data.anonymous,
                                                  method=data.method, payer=data.payer,
                                                  return_url=data.return_url))


@dataclass
class Status:
    slug: str
    contribution: UUID


@query("paylink.pfm.public.status", permission=PAY, anonymous=True, limits=LOOK_LIMIT)
def public_status(ctx: Context, data: Status) -> dict[str, Any]:
    """How a contribution went."""
    return shapes.for_contributor(pfm.contribution(data.slug, data.contribution))


# -- the place -------------------------------------------------------------------

@dataclass
class Listing(Page):
    state: str | None = None


@query("paylink.pfm.list", permission=READ, audiences=MANAGE)
def place_list(ctx: Context, data: Listing) -> dict[str, Any]:
    """The Pay For Me requests for this place's links, newest first."""
    base = str(ctx.settings(BASE) or "")
    return page_of(ctx, lambda before, limit: store().requests.page(
        before, limit, container_id=ctx.container.id, state=data.state), data,
        lambda r: shapes.request_summary(r, base))


@dataclass
class ById:
    id: UUID


@query("paylink.pfm.place.show", permission=READ, audiences=MANAGE)
def place_show(ctx: Context, data: ById) -> dict[str, Any]:
    """A request for one of this place's links, with everyone who paid."""
    return _full(pfm.of_place(ctx, data.id))


@command("paylink.pfm.refund.retry", permission=MANAGE_PERMISSION, audiences=MANAGE)
def refund_retry(ctx: Context, data: ById) -> dict[str, Any]:
    """Ask again to refund a contribution whose refund failed, such as for want of float."""
    return shapes.contribution(pfm.retry_refund(ctx, data.id))


@command(EXPIRE, permission=EXPIRE, internal=True)
def expire(ctx: Context, data: ById) -> dict[str, Any]:
    """Close a request whose time is up, refunding everyone who paid."""
    r = pfm.expire(ctx, data.id)
    return {"state": r.state if r else None}


OPERATIONS = [start, share, mine, show, cancel, contribute, public_show, public_contribute, public_status,
              place_list, place_show, refund_retry, expire]
PERMISSIONS = [ASK]
INTERNAL = [EXPIRE]
