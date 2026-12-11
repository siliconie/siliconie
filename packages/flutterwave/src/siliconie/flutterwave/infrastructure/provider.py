"""Flutterwave as a payment provider: mobile money charges (a customer, a payment method, then the charge), payouts
to mobile wallets when ``flutterwave.payouts`` is on, and its webhooks at ``/hooks/payments.flutterwave``. Cards
are not taken: that would put card numbers through the platform. Payments refund through ``pay_out``."""
from __future__ import annotations

import logging
from typing import Any

from siliconie.kernel import Incoming, plugin
from siliconie.payments.interface.providers import (FAILED, MOBILE_MONEY, SUCCEEDED, Charge, Check, Declined,
                                                    NotSetUp, Outcome, Payout, Provider, Started)

from ..application import callbacks
from ..application.accounts import account_for
from ..domain import rules
from ..domain.rules import Account
from . import client

log = logging.getLogger("siliconie.flutterwave")


class _Unclear(Exception):
    """Flutterwave gave no clear answer to a write that may have gone through."""


def _write(account: Account, path: str, body: dict[str, Any], idempotency: str, what: str) -> dict[str, Any]:
    try:
        status, answer = client.call(account, "POST", path, body, idempotency)
    except OSError:
        raise _Unclear() from None
    if status >= 500 or not isinstance(answer, dict):
        raise _Unclear()
    if not 200 <= status < 300 or str(answer.get("status") or "").lower() == "failed":
        raise Declined(rules.message_of(answer) or f"Flutterwave did not take the {what}.")
    return rules.data_of(answer)


def _number(account: str, network: str) -> tuple[str, str, str]:
    try:
        country, local = rules.phone(account)
        return country, local, rules.network_of(network, country, local)
    except rules.BadNumber:
        raise Declined("This is not a mobile number Flutterwave can take.") from None
    except rules.UnknownNetwork:
        raise Declined("Say which mobile network the number is on.") from None


def _started(data: dict[str, Any]) -> Started:
    ref, found = str(data.get("id") or ""), rules.state_of(data)
    if found is False:
        return Started(provider_ref=ref, status=FAILED, detail=rules.failure_of(data))
    return Started(provider_ref=ref, status=SUCCEEDED) if found else Started(provider_ref=ref)


@plugin("flutterwave")
class Flutterwave(Provider):
    label = "Flutterwave"
    methods = (MOBILE_MONEY,)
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
        if charge.currency not in account.currencies:
            raise NotSetUp()
        country, local, network = _number(charge.account, charge.network)
        try:
            customer = _write(account, rules.CUSTOMERS, rules.customer(account, charge.id, country, local, ""),
                              "cus" + charge.id, "customer")
            method = _write(account, rules.METHODS, rules.method(country, network, local), "pmd" + charge.id,
                            "payment method")
        except _Unclear:  # nothing was charged yet
            raise client.Failed(0, "Flutterwave gave no clear answer.") from None
        if not (customer.get("id") and method.get("id")):
            raise Declined("Flutterwave did not take the payer's details.")
        try:
            data = _write(account, rules.CHARGES, rules.charge(account, charge.id, charge.amount, charge.currency,
                                                               str(customer["id"]), str(method["id"])),
                          charge.id, "payment")
        except _Unclear:  # the prompt may have gone out: the webhook or a check settles it
            log.warning("Flutterwave gave no clear answer to a charge; its state will be checked")
            return Started()
        return _started(data)

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        account = self._account(ctx)
        if not account.payouts or payout.currency not in account.currencies:
            raise NotSetUp()
        country, local, network = _number(payout.account, payout.network)
        body = rules.transfer(payout.id, payout.amount, payout.currency, country, network, local, payout.name,
                              payout.description)
        try:
            return _started(_write(account, rules.TRANSFERS, body, payout.id, "payout"))
        except _Unclear:
            log.warning("Flutterwave gave no clear answer to a payout; its state will be checked")
            return Started()

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        """Flutterwave is asked by its own id, which a payment has once Flutterwave answered."""
        if not payment.provider_ref:
            return None
        account = self._account(ctx)
        path = (rules.CHARGES if payment.kind == "charge" else rules.TRANSFERS) + "/" + payment.provider_ref
        try:
            status, answer = client.call(account, "GET", path)
        except (client.Failed, OSError):
            return None
        data = rules.data_of(answer) if status == 200 else {}
        found = rules.state_of(data)
        if found is None:
            return None
        return Outcome(succeeded=found, id=payment.id, provider_ref=payment.provider_ref,
                       detail="" if found else rules.failure_of(data))

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        return callbacks.read(ctx, incoming.body, incoming.headers)
