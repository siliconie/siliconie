"""AzamPay as a payment provider: mobile money charges in Tanzania, payouts to mobile wallets and bank accounts,
and its callbacks at ``/hooks/payments.azampay``. AzamPay has no refund API: payments refund through
``pay_out``."""
from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlencode

from siliconie.kernel import Incoming, plugin
from siliconie.payments.interface.providers import (BANK, MOBILE_MONEY, Charge, Check, Declined, NotSetUp, Outcome,
                                                    Payout, Provider, Started)

from ..application import callbacks
from ..application.accounts import account_for
from ..domain import rules
from ..domain.rules import Account
from . import client

log = logging.getLogger("siliconie.azampay")


@plugin("azampay")
class AzamPay(Provider):
    label = "AzamPay"
    platform_setup = True  # staff set it up on the platform, for every business
    methods = (MOBILE_MONEY,)
    currencies = ("TZS",)
    networks = (*rules.NETWORKS, "Yas", "Mixx", "Halotel", "Vodacom", "M-Pesa")
    payouts = True
    payout_methods = (MOBILE_MONEY, BANK)  # banks as AzamPay names them: see azampay.bank.list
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
        try:
            body = rules.checkout(charge.id, charge.amount, charge.currency, charge.account, charge.network,
                                  account.number_format)
        except rules.BadNumber:
            raise Declined("This is not a Tanzanian mobile number.") from None
        except rules.UnknownNetwork:
            raise Declined("Say which mobile network the number is on.") from None
        status, answer = client.call(account, "POST", account.checkout_url + rules.CHECKOUT_PATH, body)
        if status == 200 and isinstance(answer, dict) and answer.get("success"):
            return Started(provider_ref=str(answer.get("transactionId") or ""))
        if 400 <= status < 500 or (status == 200 and isinstance(answer, dict)):
            raise Declined(client.message_of(answer) or "AzamPay did not take the payment.")
        raise client.Failed(status, client.message_of(answer))

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        account = self._account(ctx)
        to_bank = payout.method == BANK
        if not (account.pays_banks if to_bank else account.pays_out):
            raise NotSetUp()
        try:
            body = rules.disbursement(account, payout.id, payout.amount, payout.currency, payout.account,
                                      payout.network, payout.name, payout.description, to_bank=to_bank)
            if account.signs:
                body["checksum"] = client.checksum(account, body)
        except rules.BadNumber:
            raise Declined("This is not a Tanzanian mobile number.") from None
        except rules.UnknownNetwork:
            raise Declined("Say which mobile network the number is on.") from None
        except rules.BadBank:
            raise Declined("Say which bank, the account number and the name on the account.") from None
        except rules.BadChecksum as exc:
            log.error("the AzamPay checksum could not be made: check azampay.checksum_* (%s)", exc)
            raise NotSetUp() from None
        status, answer = client.call(account, "POST", account.disbursement_url + rules.DISBURSE_PATH, body)
        if status == 200 and isinstance(answer, dict) and answer.get("success"):
            return Started(provider_ref=str(answer.get("pgReferenceId") or ""))
        if 400 <= status < 500 or (status == 200 and isinstance(answer, dict)):
            raise Declined(client.message_of(answer) or "AzamPay did not take the payout.")
        raise client.Failed(status, client.message_of(answer))

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        """AzamPay can tell a payout's state; a charge's comes only by its callback."""
        if payment.kind == "charge" or not payment.provider_ref:
            return None
        account = self._account(ctx)
        try:
            bank = rules.network_of(payment.network, "").lower() if payment.network else ""
        except rules.UnknownNetwork:
            bank = payment.network.lower()
        if payment.method == BANK:
            bank = payment.network
        query = urlencode({"pgReferenceId": payment.provider_ref, "bankName": bank})
        status, answer = client.call(account, "GET", f"{account.disbursement_url}{rules.STATUS_PATH}?{query}")
        if status != 200:
            return None
        found = rules.status_of(answer)
        if found is None:
            return None
        return Outcome(succeeded=found, id=payment.id, provider_ref=payment.provider_ref,
                       detail="" if found else client.message_of(answer))

    def receive(self, ctx: Any, incoming: Incoming) -> list[Outcome]:
        return callbacks.read(ctx, incoming.body, incoming.query, client.verify, client.public_key)
