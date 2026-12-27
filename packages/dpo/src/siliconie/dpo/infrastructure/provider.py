"""DPO Pay as a payment provider: cards on DPO's own page, and, when ``dpo.mobile`` is on, mobile money prompts in
the countries DPO serves (``chargeTokenMobile``). Its notices come in at ``/hooks/payments.dpo`` and are never
believed: payments ask ``verifyToken``. DPO pays nothing out through this API, and refunds are not offered."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from siliconie.kernel import Incoming, plugin
from siliconie.payments.interface.providers import (CARD, MOBILE_MONEY, Charge, Check, Declined, NotSetUp, Outcome,
                                                    Provider, Started)

from ..application import callbacks
from ..application.accounts import account_for
from ..domain import rules
from ..domain.rules import Account
from . import client

log = logging.getLogger("siliconie.dpo")


@plugin("dpo")
class Dpo(Provider):
    label = "DPO Pay"
    platform_setup = True  # staff set it up on the platform, for every business
    methods = (CARD, MOBILE_MONEY)
    currencies = ()  # the place's own list (dpo.currencies) decides: see ready_for
    networks = ()
    payouts = False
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
        return account is not None and (method != MOBILE_MONEY or account.mobile)

    def collect(self, ctx: Any, charge: Charge) -> Started:
        account = self._account(ctx)
        if charge.currency.upper() not in account.currencies:
            raise NotSetUp()  # not for this currency here: another provider may take it
        if charge.method == MOBILE_MONEY and not account.mobile:
            raise NotSetUp()
        number = country = ""
        if charge.method == MOBILE_MONEY:
            try:
                number, country = rules.phone(charge.account, account.country)
            except rules.BadNumber:
                raise Declined("Give the mobile number with its country code, such as 254712345678.") from None
            if not charge.network:
                raise Declined("Say which mobile network the number is on.")
        payer = dict(charge.payer)
        if "@" in charge.account and not payer.get("email"):
            payer["email"] = charge.account
        if number and not payer.get("phone"):
            payer["phone"] = number
        when = datetime.now(timezone.utc).strftime("%Y/%m/%d %H:%M")
        answer = client.send(account, rules.create_token(account, charge.id, charge.amount, charge.currency, payer,
                                                         charge.description, charge.return_url, when))
        token = answer.get("TransToken", "")
        if answer.get("Result") != rules.PAID or not token:
            raise Declined(answer.get("ResultExplanation") or "DPO did not open the payment.")
        if charge.method == CARD:
            return Started(provider_ref=token, next_url=rules.page(account, token))
        pushed = client.send(account, rules.charge_mobile(account, token, number, charge.network, country))
        if pushed.get("Result") not in rules.PUSHED:
            raise Declined(pushed.get("ResultExplanation") or "DPO could not send the prompt to the phone.")
        return Started(provider_ref=token)

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        """How a payment went, by its DPO token. A payment DPO says was paid for another amount or currency is never
        believed: it stays waiting, for staff."""
        if not payment.provider_ref:
            return None
        account = self._account(ctx)
        found = rules.verified(client.send(account, rules.verify_token(account, payment.provider_ref)))
        if found.paid:
            wrong_amount = (found.amount is not None and payment.amount
                            and found.amount != Decimal(rules.amount(payment.amount)))
            wrong_currency = found.currency and payment.currency and found.currency != payment.currency.upper()
            if wrong_amount or wrong_currency:
                log.error("DPO says payment %s was paid as %s %s, not %s %s: left waiting for staff", payment.id,
                          found.currency, found.amount, payment.currency, payment.amount)
                return None
            return Outcome(succeeded=True, id=payment.id, provider_ref=payment.provider_ref)
        if found.failed:
            return Outcome(succeeded=False, id=payment.id, provider_ref=payment.provider_ref,
                           detail=found.explanation)
        return None

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        return callbacks.read(incoming.body, incoming.query)
