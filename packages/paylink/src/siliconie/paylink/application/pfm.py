"""Pay For Me's use cases. See ``domain.pfm`` for what a request, a contribution and a share are.

A person starts a request from a payment link, at the platform's root (the ``member`` audience), and shares its
address. Contributions are charges in the link's place, as the system, with the purpose ``paylink.pfm`` and the
contribution's id as reference; this module follows them through payments' events. Each change to a request
happens with the request locked, so two contributions at once count once each and a request funds once.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, jobs, new_id, on
from siliconie.form.interface import api as forms
from siliconie.kernel.isolation import system_context
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import MOBILE_MONEY

from ..domain import pfm as f
from ..domain import rules
from .events import RequestClosed, RequestFunded
from .paying import _entitled, find
from .ports import now, refusals, store

log = logging.getLogger("siliconie.paylink")

PURPOSE = "paylink.pfm"
EXPIRE = "paylink.pfm.expire"


def policy(there: Context) -> f.Policy:
    """The place's Pay For Me policy, from its settings."""
    s = there.settings

    def number(key: str) -> int:
        return int(s(f"paylink.pfm_{key}"))

    try:
        least = Decimal(str(s("paylink.pfm_min_contribution") or "0"))
    except ArithmeticError:
        least = Decimal("0")
    return f.Policy(enabled=bool(s("paylink.pfm_enabled")), guests=bool(s("paylink.pfm_guests")),
                    requester_limits=bool(s("paylink.pfm_requester_limits")),
                    over_target=bool(s("paylink.pfm_over_target")), expiry_hours=number("expiry_hours"),
                    max_expiry_hours=number("max_expiry_hours"), min_contribution=max(least, Decimal("0")),
                    max_contributors=number("max_contributors"), open_per_person=number("open_per_person"),
                    hold_minutes=number("hold_minutes"), share_depth=number("share_depth"),
                    shares_per_request=number("shares_per_request"),
                    share_close_minutes=number("share_close_minutes"))


def _policy_of(there: Context, req: f.Request) -> f.Policy:
    pol = f.stricter(policy(there), req.limits)
    if req.parent_id is not None:  # a share covers an exact part
        pol = replace(pol, over_target=False)
    return pol


def _person(ctx: Context) -> UUID:
    if not ctx.actor.is_a("person"):
        raise Conflict(code="sign_in_to_contribute")
    return ctx.actor.id


def _schedule(req: f.Request) -> None:
    jobs.schedule(EXPIRE, {"id": str(req.id)}, container=req.container_id, at=req.expires_at,
                  key=f"paylink:pfm:expire:{req.id}", max_attempts=5)


# -- starting -----------------------------------------------------------------

def start(ctx: Context, link_slug: str, *, amount: Any = None, message: str = "", hours: Any = None,
          show_contributors: bool = True, limits: dict | None = None) -> f.Request:
    """Ask others to pay a link for you."""
    person, link, at = _person(ctx), find(link_slug), now()
    why = rules.payable(link, at)
    if why:
        raise Conflict(code=f"link_{why}")
    with system_context(link.container_id) as there:
        pol = policy(there)
        if not pol.enabled:
            raise Conflict(code="pay_for_me_off")
        if store().requests.open_count(link.container_id, person) >= pol.open_per_person:
            raise Conflict(code="too_many_requests")
        with refusals():
            target = rules.to_pay(link, amount)
            chosen = f.limits(pol, limits)
            ends = f.expiry(pol, at, hours)
            note = f.text(message, "message")
        if link.expires_at is not None:
            ends = min(ends, link.expires_at)
        req = f.Request(id=new_id(), container_id=link.container_id, link_id=link.id, slug=rules.slug(),
                        title=link.title, currency=link.currency, target=target, requester=person, message=note,
                        show_contributors=bool(show_contributors), limits=chosen, expires_at=ends, created_at=at)
        store().requests.add(req)
        _schedule(req)
    return req


def start_for_answer(ctx: Context, answer: UUID, *, title: str, amount: str, currency: str,
                     message: str = "") -> f.Request:
    """Ask others to pay what a form's pay question asked of you. ``ctx`` is the form's place, where the money
    goes; the request opens for as long as the place's policy says."""
    person, at = _person(ctx), now()
    pol = policy(ctx)
    if not pol.enabled:
        raise Conflict(code="pay_for_me_off")
    if store().requests.open_count(ctx.container.id, person) >= pol.open_per_person:
        raise Conflict(code="too_many_requests")
    with refusals():
        ends = f.expiry(pol, at, None)
        note = f.text(message, "message")
    req = f.Request(id=new_id(), container_id=ctx.container.id, link_id=None, answer_id=answer, slug=rules.slug(),
                    title=title[:120], currency=currency, target=Decimal(amount), requester=person, message=note,
                    expires_at=ends, created_at=at)
    store().requests.add(req)
    _schedule(req)
    return req


def start_for(there: Context, person: UUID, purpose: str, reference: str, *, title: str, amount: Decimal,
              currency: str, message: str = "") -> f.Request:
    """Ask others to pay for something another package owns, such as a plan. ``there`` is the place the money goes
    to; the package hears ``paylink.request.funded`` with its ``purpose`` and ``reference`` once it is paid."""
    at = now()
    pol = policy(there)
    if not pol.enabled:
        raise Conflict(code="pay_for_me_off")
    if store().requests.open_count(there.container.id, person) >= pol.open_per_person:
        raise Conflict(code="too_many_requests")
    with refusals():
        ends = f.expiry(pol, at, None)
        note = f.text(message, "message")
    req = f.Request(id=new_id(), container_id=there.container.id, link_id=None, purpose=purpose[:60],
                    reference=reference[:100], slug=rules.slug(), title=title[:120], currency=currency,
                    target=Decimal(amount), requester=person, message=note, expires_at=ends, created_at=at)
    store().requests.add(req)
    _schedule(req)
    return req


def share(ctx: Context, slug: str, amount: Any, *, message: str = "", hours: Any = None) -> f.Request:
    """Open a share of someone's request: a request of your own that covers part of its goal."""
    person, at = _person(ctx), now()
    found = by_slug(slug)
    with system_context(found.container_id) as there:
        parent = store().requests.locked(found.id)
        pol = _policy_of(there, parent)
        shares = [s for s in store().requests.shares_of(parent.id) if s.state in (f.OPEN, f.FUNDED)]
        closes = (parent.expires_at or at) - timedelta(minutes=pol.share_close_minutes)
        why = f.share_refusal(parent, pol, at, by_requester=parent.requester == person,
                              has_share=any(s.requester == person for s in shares), shares=len(shares),
                              closes_at=closes)
        if why:
            raise Conflict(code=why)
        pledged = sum((s.target for s in shares if s.state == f.OPEN), f.ZERO)
        with refusals():
            total = f.share_amount(parent, pol, store().contributions.reserved(parent.id, at), pledged, amount)
            ends = min(f.expiry(pol, at, hours), closes)
            note = f.text(message, "message")
        child = f.Request(id=new_id(), container_id=parent.container_id, link_id=parent.link_id,
                          purpose=parent.purpose, reference=parent.reference, slug=rules.slug(),
                          title=f"Share of {parent.title}"[:120], currency=parent.currency,
                          target=total, requester=person, message=note,
                          show_contributors=parent.show_contributors, limits=dict(parent.limits),
                          parent_id=parent.id, depth=parent.depth + 1, expires_at=ends, created_at=at)
        store().requests.add(child)
        _schedule(child)
    return child


# -- contributing -------------------------------------------------------------

def by_slug(slug: str) -> f.Request:
    req = store().requests.by_slug((slug or "").strip().lower())
    if req is None:
        raise NotFound(code="pay_for_me_not_found")
    with system_context(req.container_id) as there:
        if not _entitled(there):
            raise NotFound(code="pay_for_me_not_found")
    return req


def contribute(slug: str, phone: str, amount: Any, *, network: str = "", name: str = "", message: str = "",
               anonymous: bool = False, person: UUID | None = None, method: str = "",
               payer: dict[str, str] | None = None, return_url: str = "") -> tuple[f.Contribution, str]:
    """Pay towards a request: the payer confirms on their phone, or pays a card on the provider's page, whose
    address comes back with the contribution. ``person`` is who pays, when signed in."""
    found, at = by_slug(slug), now()
    with system_context(found.container_id) as there:
        req = store().requests.locked(found.id)
        if req.state == f.OPEN and f.why_closed(req, at) == f.EXPIRED:
            _close(there, req, f.EXPIRED, "expired")
        pol = _policy_of(there, req)
        with refusals():
            total = f.contribution(req, pol, store().contributions.reserved(req.id, at), at, amount,
                                   signed_in=person is not None)
            c = f.Contribution(id=new_id(), request_id=req.id, container_id=req.container_id, amount=total,
                               currency=req.currency, person=person, name=f.text(name, "name")[:100],
                               message=f.text(message, "message"), anonymous=bool(anonymous),
                               reserved_until=at + timedelta(minutes=pol.hold_minutes), created_at=at)
        store().contributions.add(c)
        p = payments.collect(there, total, phone, purpose=PURPOSE, reference=str(c.id), network=network,
                             currency=req.currency, description=req.title[:100], person=person,
                             method=method or MOBILE_MONEY, payer=payer, return_url=return_url)
        c.payment_id = UUID(str(p["id"]))
        if p["status"] == "failed":
            c.status, c.detail, c.settled_at = f.FAILED, (p.get("detail") or "")[:200], now()
        store().contributions.save(c)
    return c, str(p.get("next_url") or "")


def contribution(slug: str, contribution_id: UUID) -> f.Contribution:
    """A contribution, for whoever holds both the request's address and the contribution's id."""
    req = by_slug(slug)
    c = store().contributions.get(contribution_id)
    if c is None or c.request_id != req.id:
        raise NotFound(code="contribution_not_found")
    return c


# -- following payments -------------------------------------------------------

def _paid(there: Context, c: f.Contribution) -> None:
    req = store().requests.locked(c.request_id)
    c = store().contributions.get(c.id)
    if c is None or c.status != f.PENDING:
        return
    at = now()
    c.settled_at, c.held = at, Decimal(payments.set_aside(there, c.payment_id, req.escrow))
    if req.state == f.OPEN and f.why_closed(req, at) == f.EXPIRED:
        _close(there, req, f.EXPIRED, "expired")
    if req.state == f.OPEN:
        c.status = f.HELD
        store().contributions.save(c)
        req.collected += c.amount
        req.contributors += 1
        store().requests.save(req)
        if req.collected >= req.target:
            _fund(there, req)
        return
    c.late = True
    if req.state == f.FUNDED:  # the place keeps what comes after the goal
        payments.let_go(there, req.escrow, c.currency, c.held, f"late:{c.id}")
        c.status = f.RELEASED
        store().contributions.save(c)
    else:
        _refund(there, req, c)


def _failed(c: f.Contribution, detail: str) -> None:
    if c.status == f.PENDING:
        c.status, c.detail, c.settled_at = f.FAILED, detail[:200], now()
        store().contributions.save(c)


def _release_all(req: f.Request) -> None:
    """Mark what a request held as gone to the place, a funded share's own contributions too."""
    for c in store().contributions.of_request(req.id):
        if c.status == f.HELD and not c.late:
            c.status = f.RELEASED
            store().contributions.save(c)
            if c.share_id is not None:
                share = store().requests.get(c.share_id)
                if share is not None:
                    _release_all(share)


def _fund(there: Context, req: f.Request) -> None:
    """A request met its goal."""
    at = now()
    req.state, req.funded_at, req.closed_at = f.FUNDED, at, at
    store().requests.save(req)
    held = store().contributions.of_request(req.id)
    total = sum((c.held for c in held if c.status == f.HELD and not c.late), f.ZERO)
    if req.parent_id is not None:
        _share_funded(there, req, total)
    else:
        payments.let_go(there, req.escrow, req.currency, total, "funded")
        _release_all(req)
        if req.link_id is not None:
            store().links.counted(req.link_id, str(req.collected))
        if req.answer_id is not None:
            forms.payment_settled(there, req.answer_id, req.id, True)
        there.emit(RequestFunded(request=req.id, container=req.container_id, link=req.link_id,
                                 amount=str(req.collected), currency=req.currency, requester=req.requester,
                                 answer=req.answer_id, purpose=req.purpose, reference=req.reference))
    _close_shares(there, req)


def _share_funded(there: Context, share: f.Request, total: Decimal) -> None:
    """A share met its goal: it counts as one contribution on the request it shares, if that is still open."""
    parent = store().requests.locked(share.parent_id)
    at = now()
    if parent.state == f.OPEN and f.why_closed(parent, at) == f.EXPIRED:
        _close(there, parent, f.EXPIRED, "expired")
    if parent.state == f.OPEN:
        payments.move_aside(there, share.escrow, parent.escrow, share.currency, total, f"share:{share.id}")
        store().contributions.add(f.Contribution(
            id=new_id(), request_id=parent.id, container_id=parent.container_id, amount=share.collected,
            currency=parent.currency, status=f.HELD, held=total, person=share.requester, name="",
            share_id=share.id, created_at=at, settled_at=at))
        parent.collected += share.collected
        parent.contributors += 1
        store().requests.save(parent)
        if parent.collected >= parent.target:
            _fund(there, parent)
    elif parent.state == f.FUNDED:  # it was met without this share: the place keeps the share's money too
        payments.let_go(there, share.escrow, share.currency, total, "funded")
        _release_all(share)
    else:  # it closed without its goal: the share's contributions are refunded
        _close(there, share, f.CANCELLED, "request_closed")


# -- closing without the goal -------------------------------------------------

def _close(there: Context, req: f.Request, state: str, reason: str) -> None:
    """Expire or cancel a request: every contribution that counted is refunded, a funded share's through the
    share, and its open shares close too."""
    req.state, req.reason, req.closed_at = state, reason, now()
    store().requests.save(req)
    for c in store().contributions.of_request(req.id):
        if c.status != f.HELD:
            continue
        if c.share_id is None:
            _refund(there, req, c)
            continue
        share = store().requests.locked(c.share_id)
        payments.move_aside(there, req.escrow, share.escrow, req.currency, c.held, f"unshare:{share.id}")
        c.status = f.REFUNDED  # given back through its share
        store().contributions.save(c)
        _close(there, share, f.CANCELLED, "request_closed")
    _close_shares(there, req)
    if req.answer_id is not None and req.parent_id is None:
        forms.payment_settled(there, req.answer_id, req.id, False)  # the answer may be given again
    if req.purpose and req.parent_id is None:
        there.emit(RequestClosed(request=req.id, container=req.container_id, requester=req.requester, state=state,
                                 reason=reason, purpose=req.purpose, reference=req.reference))


def _close_shares(there: Context, req: f.Request) -> None:
    for s in store().requests.shares_of(req.id):
        if s.state == f.OPEN:
            _close(there, store().requests.locked(s.id), f.CANCELLED, "request_closed")


def _refund(there: Context, req: f.Request, c: f.Contribution) -> None:
    """Give a contribution back: what it set aside returns to the place, which refunds the payer. A fee the
    platform took on it is not given back."""
    payments.let_go(there, req.escrow, c.currency, c.held, f"refund:{c.id}")
    paid = payments.payment(there, c.payment_id) if c.payment_id else None
    back = c.amount - Decimal(str((paid or {}).get("fee") or "0"))
    c.status = f.REFUNDING
    try:
        payments.refund(there, c.payment_id, back, f"Refund: {req.title}"[:200])
    except (Conflict, Invalid, NotFound) as exc:
        c.status, c.detail = f.REFUND_FAILED, (getattr(exc, "code", "") or "refund_failed")[:200]
    store().contributions.save(c)


def expire(there: Context, request_id: UUID) -> f.Request | None:
    req = store().requests.locked(request_id)
    if req is not None and req.state == f.OPEN and f.why_closed(req, now()) == f.EXPIRED:
        _close(there, req, f.EXPIRED, "expired")
    return req


def cancel(ctx: Context, slug: str) -> f.Request:
    """The requester calls the request off while it is open: every contribution is refunded."""
    person, found = _person(ctx), by_slug(slug)
    if found.requester != person:
        raise NotFound(code="pay_for_me_not_found")
    with system_context(found.container_id) as there:
        req = store().requests.locked(found.id)
        if req.state != f.OPEN:
            raise Conflict(code=f"request_{req.state}")
        _close(there, req, f.CANCELLED, "requester")
    return store().requests.get(found.id)


def call_off(there: Context, slug: str, reason: str) -> bool:
    """Close an open request for what the place no longer sells (such as a voided invoice): every contribution is
    refunded. Answers False when there is no such open request in the place."""
    found = store().requests.by_slug((slug or "").strip().lower())
    if found is None or found.container_id != there.container.id:
        return False
    req = store().requests.locked(found.id)
    if req.state != f.OPEN:
        return False
    _close(there, req, f.CANCELLED, reason[:60] or "owner")
    return True


def retry_refund(there: Context, contribution_id: UUID) -> f.Contribution:
    """Ask again to refund a contribution whose refund failed."""
    c = store().contributions.get(contribution_id)
    if c is None or c.container_id != there.container.id:
        raise NotFound(code="contribution_not_found")
    if c.status != f.REFUND_FAILED:
        raise Conflict(code="not_refund_failed")
    _refund(there, store().requests.get(c.request_id), c)
    return store().contributions.get(c.id)


# -- reading -------------------------------------------------------------------

def reserved(req: f.Request) -> Decimal:
    return store().contributions.reserved(req.id, now())


def mine(ctx: Context, slug: str) -> f.Request:
    req = by_slug(slug)
    if req.requester != _person(ctx):
        raise NotFound(code="pay_for_me_not_found")
    return req


def of_place(there: Context, request_id: UUID) -> f.Request:
    req = store().requests.get(request_id)
    if req is None or req.container_id != there.container.id:
        raise NotFound(code="pay_for_me_not_found")
    return req


# -- payments' events ----------------------------------------------------------

def _of(event: Any) -> f.Contribution | None:
    if event.purpose != PURPOSE:
        return None
    try:
        return store().contributions.get(UUID(event.reference))
    except ValueError:
        return None


@on("payments.payment.succeeded")
def payment_succeeded(ctx: Context, event: Any) -> None:
    c = _of(event)
    if c is None:
        return
    with system_context(c.container_id) as there:
        if event.kind == "charge":
            _paid(there, c)
        elif event.kind == "refund" and c.status in (f.REFUNDING, f.REFUND_FAILED):
            c.status, c.detail = f.REFUNDED, ""
            store().contributions.save(c)


@on("payments.payment.failed")
def payment_failed(ctx: Context, event: Any) -> None:
    c = _of(event)
    if c is None:
        return
    with system_context(c.container_id) as there:
        p = payments.payment(there, event.payment) or {}
        if event.kind == "charge":
            _failed(c, p.get("detail") or "")
        elif event.kind == "refund" and c.status == f.REFUNDING:
            c.status, c.detail = f.REFUND_FAILED, (p.get("detail") or "refund_failed")[:200]
            store().contributions.save(c)


LISTENERS = [payment_succeeded, payment_failed]
