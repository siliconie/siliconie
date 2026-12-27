"""Vodacom M-Pesa as a payment provider: C2B charges in Tanzania, B2C payouts when a payout shortcode is set, and
its callbacks at ``/hooks/payments.vodacom``. M-Pesa's OpenAPI refunds by reversal, which this package does not
use yet: payments refund through ``pay_out``."""
from __future__ import annotations

import logging
from typing import Any

from siliconie.kernel import Incoming, plugin
from siliconie.payments.interface.providers import (MOBILE_MONEY, Charge, Check, Declined, NotSetUp, Outcome,
                                                    Payout, Provider, Started)

from ..application import callbacks
from ..application.accounts import account_for
from ..domain import rules
from ..domain.rules import Account
from . import client

log = logging.getLogger("siliconie.vodacom")


def _number(account: str) -> str:
    try:
        return rules.phone(account)
    except rules.BadNumber:
        raise Declined("This is not a Tanzanian mobile number.") from None


def _started(our: str, send: Any, what: str) -> Started:
    """What M-Pesa answered: taken, refused for good, or unclear (then the check settles it)."""
    try:
        status, answer = send()
    except (client.Failed, OSError):
        log.warning("M-Pesa gave no clear answer to a %s; its state will be checked", what)
        return Started(provider_ref=rules.reference(our))
    code = rules.code_of(answer)
    if code == rules.OK:
        return Started(provider_ref=rules.their_id(answer) or rules.reference(our))
    if status >= 500 or code in rules.UNCLEAR or not isinstance(answer, dict):
        log.warning("M-Pesa gave no clear answer to a %s (%s); its state will be checked", what, code or status)
        return Started(provider_ref=rules.reference(our))
    raise Declined(rules.message_of(answer) or f"M-Pesa did not take the {what}.")


@plugin("vodacom")
class Vodacom(Provider):
    label = "Vodacom M-Pesa"
    platform_setup = True  # staff set it up on the platform, for every business
    methods = (MOBILE_MONEY,)
    currencies = ("TZS",)
    networks = ("Vodacom", "M-Pesa", "Mpesa")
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

    def collect(self, ctx: Any, charge: Charge) -> Started:
        account = self._account(ctx)
        body = rules.c2b(account, charge.id, charge.amount, charge.currency, _number(charge.account),
                         charge.description)
        return _started(charge.id, lambda: client.call(account, "POST", rules.C2B_PATH, body,
                                                       timeout=client.PAYMENT_TIMEOUT), "payment")

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        account = self._account(ctx)
        if not account.payout_shortcode:
            raise NotSetUp()
        body = rules.b2c(account, payout.id, payout.amount, payout.currency, _number(payout.account),
                         payout.description)
        return _started(payout.id, lambda: client.call(account, "POST", rules.B2C_PATH, body,
                                                       timeout=client.PAYMENT_TIMEOUT), "payout")

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        account = self._account(ctx)
        shortcode = account.payout_shortcode if payment.kind != "charge" else account.shortcode
        try:
            status, answer = client.status(account, payment.provider_ref or rules.reference(payment.id), shortcode)
        except (client.Failed, OSError):
            return None
        found = rules.status_of(answer) if status == 200 else None
        if found is None:
            return None
        return Outcome(succeeded=found, id=payment.id, provider_ref=payment.provider_ref,
                       detail="" if found else rules.message_of(answer) or "M-Pesa says it failed.")

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        return callbacks.read(ctx, incoming.body, incoming.query)
