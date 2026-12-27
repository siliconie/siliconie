"""SonicPesa as a payment provider, like any other: a place with a SonicPesa business and API key can take mobile
money, pay out and refund through it, and SonicPesa routes each payment to its own providers. Callbacks arrive at
``/hooks/payments.sonicpesa``; each one only makes payments ask SonicPesa how the transaction stands."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Incoming, plugin
from siliconie.payments.interface.providers import (CARD, MOBILE_MONEY, Charge, Check, Declined, NotSetUp, Outcome,
                                                    Payout, Provider, Refund, Started)

from ..application import callbacks
from ..domain import rules
from ..domain.rules import Account
from . import client


def account_for(ctx: Any) -> Account | None:
    ref = ctx.settings("sonicpesa.api_key")
    account = Account(api_key=str(ctx.secret(ref) or "") if ref else "",
                      business=str(ctx.settings("sonicpesa.business") or "").strip(),
                      base_url=(str(ctx.settings("sonicpesa.base_url") or "").strip() or rules.LIVE).rstrip("/"))
    return account if account.complete else None


def _started(status: int, answer: Any, what: str) -> Started:
    if 200 <= status < 300:
        state = rules.status(answer)
        if state == rules.FAILED:
            raise Declined(str(rules.data(answer).get("detail") or f"SonicPesa could not make the {what}."))
        found = rules.data(answer)
        return Started(provider_ref=str(found.get("reference") or ""),
                       status=rules.SUCCEEDED if state == rules.SUCCEEDED else "sent",
                       next_url=rules.page(found.get("next_url")))
    if status in (401, 403):
        raise NotSetUp()
    if 400 <= status < 500:
        raise Declined(rules.message(answer) or f"SonicPesa did not take the {what}.")
    raise client.Failed(status, rules.message(answer))


@plugin("sonicpesa")
class SonicPesa(Provider):
    label = "SonicPesa"
    platform_setup = True  # staff set it up on the platform, for every business
    methods = (MOBILE_MONEY, CARD)  # a card: SonicPesa's checkout page, which the payer is sent to
    payout_methods = (MOBILE_MONEY,)
    currencies = ("TZS",)
    payouts = True
    refunds = True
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
        if charge.method == CARD:
            email = charge.account if "@" in charge.account else ""
            payload = rules.body(reference=charge.id, amount=rules.amount(charge.amount), method="card", email=email,
                                 phone="" if email else charge.account, currency=charge.currency,
                                 description=charge.description[:100], payer=rules.payer(charge.payer),
                                 return_url=charge.return_url)
        else:
            payload = rules.body(reference=charge.id, amount=rules.amount(charge.amount), phone=charge.account,
                                 network=charge.network, currency=charge.currency,
                                 description=charge.description[:100])
        return _started(*client.call(account, rules.COLLECT, payload, charge.id), "payment")

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        account = self._account(ctx)
        payload = rules.body(reference=payout.id, amount=rules.amount(payout.amount), phone=payout.account,
                             name=payout.name, network=payout.network, currency=payout.currency,
                             description=payout.description[:100])
        return _started(*client.call(account, rules.PAY_OUT, payload, payout.id), "payout")

    def refund(self, ctx: Any, refund: Refund) -> Started:
        account = self._account(ctx)
        payload = rules.body(reference=refund.id, payment=refund.charge_ref or refund.charge_id,
                             amount=rules.amount(refund.amount), description=refund.description[:100])
        return _started(*client.call(account, rules.REFUND, payload, refund.id), "refund")

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        account = self._account(ctx)
        reference = payment.provider_ref or payment.id
        status, answer = client.call(account, rules.CHECK, {"reference": reference})
        if not 200 <= status < 300:
            return None
        found = rules.data(answer)
        state = str(found.get("status") or "")
        if state not in (rules.SUCCEEDED, rules.FAILED):
            return None
        if state == rules.SUCCEEDED and payment.amount and found.get("amount") is not None \
                and rules.amount(found["amount"]) != rules.amount(payment.amount):
            return None  # moved another amount: left waiting, for staff
        return Outcome(succeeded=state == rules.SUCCEEDED, id=payment.id, provider_ref=reference,
                       detail="" if state == rules.SUCCEEDED else str(found.get("detail") or ""))

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        return callbacks.read(incoming.body)
