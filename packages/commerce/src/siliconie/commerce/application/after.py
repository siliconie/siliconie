"""After a sale: returns (asked by the buyer within the place's days, approved or refused by the place, the goods
received back onto the shelf or digital goods taken back), refunds (recorded by the place once it gave the money
back, or sent online through the payments that paid the order), and reviews of what was bought (one per line, with
one reply from the place)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from siliconie.kernel import Conflict, Context, Invalid, NotFound
from siliconie.kernel.isolation import system_context

from siliconie.billing.interface import api as billing

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .orders import find, line_reference
from .ports import as_uuid, now, offer, refusals, store


# Refunds.

def record_refund(ctx: Context, order: e.Order, amount: Any, method: str = "", ref: str = "",
                  return_id: Any = None) -> e.Refund:
    """The place gave money back (by mobile money, bank or cash): record it, at most what was paid."""
    with refusals():
        method = rules.text(method, "method", 60)
        ref = rules.text(ref, "reference", 100)
    try:
        value = rules.money(Decimal(str(amount)))
    except Exception:
        raise Invalid(fields={"amount": "invalid_amount"}) from None
    _paid(order)
    if value <= 0 or value > _left(order):
        raise Invalid(fields={"amount": "more_than_paid" if value > 0 else "invalid_amount"})
    refund = e.Refund(id=uuid4(), order_id=order.id, container_id=order.container_id, amount=value, method=method,
                      reference=ref, return_id=return_id, by=None if ctx.actor.system else ctx.actor.id, at=now())
    store().refunds.add(refund)
    _given(ctx, refund)
    return refund


def _paid(order: e.Order) -> None:
    if order.status not in (e.PAID, e.FULFILLED, e.CANCELLED) or order.paid_at is None:
        raise Conflict(code="order_not_paid")


def _left(order: e.Order) -> Decimal:
    """What may still be given back: what was paid, less what was given and what is on its way online."""
    sending = sum((r.amount for r in store().refunds.of(order.id) if r.status == e.REFUND_SENT), e.ZERO)
    return order.total - order.refunded - sending


def _given(ctx: Context, refund: e.Refund) -> None:
    """The money is back with the buyer: count it on the order, and tell them."""
    s = store()
    order = s.orders.locked(refund.order_id)
    order.refunded += refund.amount
    order.refund_due = max(e.ZERO, order.refund_due - refund.amount)
    order.updated_at = now()
    s.orders.save(order)
    ctx.emit(ev.RefundRecorded(refund=refund.id, order=order.id, container=order.container_id, buyer=order.buyer,
                               number=order.number, amount=str(refund.amount), currency=order.currency))


def refundable_online(order: e.Order) -> Decimal:
    """What may be sent back online: what was paid online and not yet given or on its way back."""
    if not order.invoice_id or order.paid_at is None:
        return e.ZERO
    with system_context(order.container_id) as there:
        online = billing.refundable(there, order.invoice_id)
    return max(e.ZERO, min(online, _left(order)))


def send_refund(ctx: Context, order: e.Order, amount: Any = None, return_id: Any = None) -> list[e.Refund]:
    """Send money back to the buyer through the payments that paid the order: ``amount``, or else what is owed back,
    or else all that may go back. Each refund stays ``sent`` until its provider answers."""
    _paid(order)
    can = refundable_online(order)
    if can <= 0:
        raise Conflict(code="nothing_to_refund_online")
    try:
        value = rules.money(Decimal(str(amount))) if amount not in (None, "") else (order.refund_due or can)
    except Exception:
        raise Invalid(fields={"amount": "invalid_amount"}) from None
    if value <= 0 or value > can:
        raise Invalid(fields={"amount": "more_than_paid_online" if value > 0 else "invalid_amount"})
    s, out = store(), []
    with system_context(order.container_id) as there:
        started = billing.refund(there, order.invoice_id, value, f"Refund on {order.number}")
        for found in started:
            refund = e.Refund(id=uuid4(), order_id=order.id, container_id=order.container_id,
                              amount=Decimal(str(found["amount"])), method="online", reference=order.number,
                              return_id=return_id, by=None if ctx.actor.system else ctx.actor.id, at=now(),
                              status=e.REFUND_SENT, payment_id=UUID(str(found["id"])))
            s.refunds.add(refund)
            if found["status"] in ("succeeded", "failed"):
                refund = settle_refund(there, refund.payment_id, found["status"] == "succeeded",
                                       found.get("detail") or "") or refund
            out.append(refund)
    return out


def settle_refund(ctx: Context, payment_id: UUID, succeeded: bool, detail: str = "") -> e.Refund | None:
    """The provider answered a refund sent online. Answers come at least once: a settled refund stays so."""
    s = store()
    refund = s.refunds.by_payment(payment_id)
    if refund is None or refund.status != e.REFUND_SENT:
        return refund
    refund.status = e.REFUND_DONE if succeeded else e.REFUND_FAILED
    refund.detail = "" if succeeded else (detail or "The refund did not go through.")[:500]
    s.refunds.save(refund)
    if succeeded:
        _given(ctx, refund)
    if refund.return_id is not None:
        _close_return(ctx, refund.return_id)
    return refund


# Returns.

def find_return(return_id: Any, place: Any) -> e.Return:
    try:
        found = store().returns.get(as_uuid(return_id))
    except ValueError:
        found = None
    if found is None or found.container_id != place:
        raise NotFound(code="return_not_found")
    return found


def ask_return(ctx: Context, line_id: Any, quantity: Any, reason: str) -> e.Return:
    """The buyer asks to send something back, within the place's days (``commerce.return_days``)."""
    s = store()
    try:
        line = s.lines.get(as_uuid(line_id))
    except ValueError:
        line = None
    order = find(line.order_id, buyer=ctx.actor.id) if line is not None else None
    if line is None or order is None:
        raise NotFound(code="line_not_found")
    with refusals():
        q = rules.quantity(quantity)
        reason = rules.text(reason, "reason", 1000, required=True)
        open_q = sum((r.quantity for r in s.returns.of_order(order.id)
                      if r.line_id == line.id and r.status in (e.REQUESTED, e.APPROVED)), Decimal(0))
        rules.returnable(line, q + open_q)
    if not offer(line.offer_type).returnable:
        raise Conflict(code="not_returnable")
    with system_context(order.container_id) as there:
        days = int(there.settings("commerce.return_days") or 0)
    if not days or (line.completed_at and now() > line.completed_at + timedelta(days=days)):
        raise Conflict(code="return_window_closed")
    found = e.Return(id=uuid4(), order_id=order.id, line_id=line.id, container_id=order.container_id,
                     person=ctx.actor.id, quantity=q, reason=reason, created_at=now())
    s.returns.add(found)
    ctx.emit(ev.ReturnRequested(return_id=found.id, order=order.id, container=order.container_id,
                                buyer=order.buyer, number=order.number))
    return found


def _decided(ctx: Context, ret: e.Return, order: e.Order) -> None:
    store().returns.save(ret)
    ctx.emit(ev.ReturnDecided(return_id=ret.id, order=order.id, container=order.container_id, buyer=order.buyer,
                              number=order.number, status=ret.status, note=ret.note))


def decide_return(ctx: Context, ret: e.Return, approve: bool, note: str = "", amount: Any = None) -> e.Return:
    """The place approves a return, with what it will refund (the line's price by default), or refuses it."""
    if ret.status != e.REQUESTED:
        raise Conflict(code="return_decided")
    order = find(ret.order_id)
    line = store().lines.get(ret.line_id)
    with refusals():
        ret.note = rules.text(note, "note", 1000, required=not approve)
    if approve:
        taken = Decimal(str((line.detail or {}).get("discount") or 0))  # its part of the order's discounts
        most = rules.money((line.total - taken) * ret.quantity / line.quantity)
        try:
            value = most if amount in (None, "") else rules.money(Decimal(str(amount)))
        except Exception:
            raise Invalid(fields={"amount": "invalid_amount"}) from None
        if value < 0 or value > min(most, order.total - order.refunded):
            raise Invalid(fields={"amount": "more_than_paid"})
        ret.amount = value
    ret.status, ret.decided_at = (e.APPROVED if approve else e.REJECTED), now()
    _decided(ctx, ret, order)
    return ret


def receive_return(ctx: Context, ret: e.Return) -> e.Return:
    """What was returned came back: goods go back on the shelf; digital goods are taken back."""
    if ret.status != e.APPROVED:
        raise Conflict(code="return_not_approved")
    s = store()
    order, line = find(ret.order_id), s.lines.get(ret.line_id)
    offer(line.offer_type).take_back(ctx, line.offer_id, ret.quantity, line_reference(line),
                                     f"commerce.return:{ret.id}", f"Returned from {order.number}")
    line.returned += ret.quantity
    s.lines.save(line)
    ret.status, ret.received_at = e.RECEIVED, now()
    _decided(ctx, ret, order)
    return ret


def refund_return(ctx: Context, ret: e.Return, method: str = "", ref: str = "", *, online: bool = False) -> e.Return:
    """Give back what the place approved for a return it received: say it paid it back (``method``, ``ref``), or
    send it back ``online`` through the payments that paid the order. Sent online, the return is refunded once every
    refund for it went through; one that failed may be sent again, or paid back by hand."""
    if ret.status != e.RECEIVED:
        raise Conflict(code="return_not_received")
    order = find(ret.order_id)
    mine = [r for r in store().refunds.of(order.id) if r.return_id == ret.id]
    if any(r.status == e.REFUND_SENT for r in mine):
        raise Conflict(code="refund_on_its_way")
    left = ret.amount - sum((r.amount for r in mine if r.status == e.REFUND_DONE), e.ZERO)
    if left > 0:
        if online:
            send_refund(ctx, order, left, return_id=ret.id)
        else:
            record_refund(ctx, order, left, method, ref, return_id=ret.id)
    _close_return(ctx, ret.id)
    return store().returns.get(ret.id)


def return_refund_state(ret: e.Return) -> dict[str, Any]:
    """For a return received back: whether its refund may be sent online, whether one is on its way, and why the
    last one sent online failed, if it did."""
    order = find(ret.order_id)
    mine = [r for r in store().refunds.of(order.id) if r.return_id == ret.id]
    left = ret.amount - sum((r.amount for r in mine if r.status == e.REFUND_DONE), e.ZERO)
    failed = [r for r in mine if r.status == e.REFUND_FAILED]
    return {"refund_on_its_way": any(r.status == e.REFUND_SENT for r in mine),
            "refund_online": left > 0 and refundable_online(order) >= left,
            "refund_failed": failed[-1].detail if failed else ""}


def _close_return(ctx: Context, return_id: UUID) -> None:
    """A return is refunded once what was approved for it was given back, with nothing still on its way."""
    ret = store().returns.get(return_id)
    if ret is None or ret.status != e.RECEIVED:
        return
    mine = [r for r in store().refunds.of(ret.order_id) if r.return_id == ret.id]
    given = sum((r.amount for r in mine if r.status == e.REFUND_DONE), e.ZERO)
    if given >= ret.amount and not any(r.status == e.REFUND_SENT for r in mine):
        ret.status, ret.refunded_at = e.REFUNDED, now()
        _decided(ctx, ret, find(ret.order_id))


# Reviews.

def review(ctx: Context, line_id: Any, rating: Any, comment: str = "") -> e.Review:
    """The buyer reviews something they received, once."""
    s = store()
    try:
        line = s.lines.get(as_uuid(line_id))
    except ValueError:
        line = None
    order = find(line.order_id, buyer=ctx.actor.id) if line is not None else None
    if line is None or order is None:
        raise NotFound(code="line_not_found")
    if line.status != e.COMPLETED:
        raise Conflict(code="line_not_completed")
    if s.reviews.of_line(line.id) is not None:
        raise Conflict(code="already_reviewed")
    with refusals():
        value = rules.rating(rating)
        comment = rules.text(comment, "comment", 2000)
    found = e.Review(id=uuid4(), line_id=line.id, order_id=order.id, item_id=line.item_id,
                     container_id=order.container_id, person=ctx.actor.id, rating=value, comment=comment,
                     created_at=now())
    s.reviews.add(found)
    ctx.emit(ev.ReviewPosted(review=found.id, item=line.item_id, container=order.container_id, rating=value))
    return found


def reply(ctx: Context, review_id: Any, text: str) -> e.Review:
    """The place answers a review of its item, once."""
    try:
        found = store().reviews.get(as_uuid(review_id))
    except ValueError:
        found = None
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="review_not_found")
    if found.reply:
        raise Conflict(code="already_replied")
    with refusals():
        found.reply = rules.text(text, "reply", 2000, required=True)
    found.replied_at = now()
    store().reviews.save(found)
    return found
