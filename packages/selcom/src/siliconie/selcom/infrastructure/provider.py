"""Selcom as a payment provider: mobile money charges in Tanzania (an order, then a push to the payer's
phone), cards on Selcom's own checkout page once ``selcom.cards`` is on, payouts to mobile wallets when
``selcom.payouts`` is on, and its callbacks at ``/hooks/payments.selcom``. Selcom has no refund API: payments
refund through ``pay_out``."""
from __future__ import annotations

import logging
from typing import Any

from siliconie.kernel import Incoming, plugin
from siliconie.payments.interface.providers import (CARD, MOBILE_MONEY, Charge, Check, Declined, NotSetUp, Outcome,
                                                    Payout, Provider, Started)

from ..application import callbacks
from ..application.accounts import account_for
from ..domain import rules
from ..domain.rules import Account
from . import client

log = logging.getLogger("siliconie.selcom")


def _number(account: str) -> str:
    try:
        return rules.phone(account)
    except rules.BadNumber:
        raise Declined("This is not a Tanzanian mobile number.") from None


def _taken(status: int, answer: Any, what: str) -> None:
    """Raise unless Selcom took the request: Declined when it refused for good."""
    if rules.code_of(answer) in (rules.DONE, rules.IN_PROGRESS):
        return
    if 400 <= status < 500 or (status == 200 and isinstance(answer, dict)):
        raise Declined(rules.message_of(answer) or f"Selcom did not take the {what}.")
    raise client.Failed(status, rules.message_of(answer))


@plugin("selcom")
class Selcom(Provider):
    label = "Selcom"
    platform_setup = True  # staff set it up on the platform, for every business
    methods = (MOBILE_MONEY, CARD)
    card_fields = ("phone", "address", "city")  # its card checkout wants the payer's billing address
    payout_methods = (MOBILE_MONEY,)
    currencies = ("TZS",)
    networks = ("Mpesa", "Airtel", "Tigo", "Halopesa", "Yas", "Mixx", "Halotel", "Vodacom", "M-Pesa")
    payouts = True
    refunds = False
    callbacks = True

    def _account(self, ctx: Any) -> Account:
        account = account_for(ctx)
        if account is None:
            raise NotSetUp()
        return account

    def ready(self, ctx: Any) -> bool:
        return account_for(ctx) is not None

    def ready_for(self, ctx: Any, method: str) -> bool:
        account = account_for(ctx)
        return account is not None and (method != CARD or account.cards)

    def _card(self, account: Account, charge: Charge) -> Started:
        if not account.cards:
            raise NotSetUp()
        try:
            body = rules.card_order(account, charge.id, charge.amount, charge.currency, charge.payer,
                                    charge.account if "@" in charge.account else "", charge.description,
                                    charge.return_url)
        except rules.MissingBilling as exc:
            raise Declined(f"Selcom needs the payer's {', '.join(exc.fields)} to take a card.") from None
        except rules.BadNumber:
            raise Declined("The payer's phone is not a Tanzanian mobile number.") from None
        status, answer = client.post(account, rules.ORDER_PATH, body, rules.ORDER_FIELDS)
        _taken(status, answer, "order")
        page = rules.gateway_url(answer)
        if not page:
            raise Declined("Selcom gave no page to pay the card on.")
        return Started(provider_ref=rules.order_id(charge.id), next_url=page)

    def collect(self, ctx: Any, charge: Charge) -> Started:
        account = self._account(ctx)
        if charge.method == CARD:
            return self._card(account, charge)
        number = _number(charge.account)
        body = rules.order(account, charge.id, charge.amount, charge.currency, number, charge.payer.get("name", ""),
                           charge.description, charge.payer.get("email", ""), charge.return_url)
        status, answer = client.post(account, rules.MINIMAL_ORDER_PATH, body, rules.signed(body))
        _taken(status, answer, "order")
        ref = rules.order_id(charge.id)
        try:
            push = rules.push(charge.id, number)
            status, answer = client.post(account, rules.PUSH_PATH, push, rules.signed(push))
            _taken(status, answer, "payment")
        except (client.Failed, OSError):  # no clear answer: the prompt may have gone out, so the check settles it
            log.warning("Selcom gave no clear answer to a payment push; its state will be checked")
        return Started(provider_ref=ref)

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        account = self._account(ctx)
        if not account.payouts:
            raise NotSetUp()
        if not account.pin:
            raise NotSetUp()
        try:
            body = rules.cash_in(account, payout.id, payout.amount, _number(payout.account), payout.network)
        except rules.UnknownNetwork:
            raise Declined("Say which mobile network the number is on.") from None
        status, answer = client.post(account, rules.CASH_IN_PATH, body, rules.CASH_IN_FIELDS)
        _taken(status, answer, "payout")
        ref = rules.order_id(payout.id, payout=True)
        return Started(provider_ref=ref)

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        """Selcom tells a charge's state by its order, and a payout's by its cash-in. A paid order for another
        amount than the payment is never believed: it stays waiting, for staff."""
        account = self._account(ctx)
        if payment.kind != "charge":
            ref = payment.provider_ref or rules.order_id(payment.id, payout=True)
            query = {"transid": ref}
            status, answer = client.get(account, rules.CASH_IN_STATUS_PATH, query, rules.CASH_IN_STATUS_FIELDS)
            found = rules.cash_in_status(answer) if status == 200 else None
            return Outcome(succeeded=True, id=payment.id, provider_ref=ref) if found else None
        ref = payment.provider_ref or rules.order_id(payment.id)
        status, answer = client.get(account, rules.STATUS_PATH, {"order_id": ref}, rules.STATUS_FIELDS)
        found = rules.status_of(answer) if status == 200 else None
        if found is None:
            return None
        paid = rules.paid_amount(answer)
        if found and paid is not None and payment.amount and paid != rules.amount(payment.amount):
            log.error("Selcom says order %s was paid for %s, not %s: left waiting for staff", ref, paid,
                      rules.amount(payment.amount))
            return None
        return Outcome(succeeded=found, id=payment.id, provider_ref=ref,
                       detail="" if found else rules.message_of(answer))

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        return callbacks.read(ctx, incoming.body, incoming.query)
