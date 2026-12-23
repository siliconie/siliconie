"""Test payments as a payment provider: it takes charges, payouts and refunds without moving money, and answers by
the number (see ``domain.rules``). It carries every test payment (payments' ``test=True``), on any server. For a
real payment it is ready only while Django's ``DEBUG`` is on and the place leaves ``testpay.enabled`` on, so a
production server never carries a real payment through it."""
from __future__ import annotations

from typing import Any

from django.conf import settings

from siliconie.kernel import plugin
from siliconie.payments.interface.providers import (BANK, CARD, FAILED, MOBILE_MONEY, SUCCEEDED, Charge, Check,
                                                    Declined, Outcome, Payout, Provider, Refund, Started)

from ..domain import rules

DETAIL = {rules.FAIL: "The payer did not confirm (test number ending 111)."}


def _started(ctx: Any, account: str, ours: str) -> Started:
    outcome = rules.outcome_of(account)
    if outcome == rules.DECLINE:
        raise Declined("This test number is refused (it ends in 000).")
    ref = rules.reference(outcome, ours)
    if outcome == rules.SILENT or ctx.settings("testpay.answer") == rules.LATER:
        return Started(provider_ref=ref)
    return Started(provider_ref=ref, status=SUCCEEDED if outcome == rules.SUCCEED else FAILED,
                   detail=DETAIL.get(outcome, ""))


@plugin("testpay")
class TestPay(Provider):
    label = "Test payments (no money moves)"
    methods = (MOBILE_MONEY, BANK, CARD)
    payout_methods = (MOBILE_MONEY, BANK)
    payouts = True
    refunds = True
    sandbox = True  # carries every test payment, on any server

    def ready(self, ctx: Any) -> bool:
        """For real payments: only on a development server. Test payments come here whatever this says."""
        return bool(settings.DEBUG) and bool(ctx.settings("testpay.enabled"))

    def collect(self, ctx: Any, charge: Charge) -> Started:
        return _started(ctx, charge.account, charge.id)

    def pay_out(self, ctx: Any, payout: Payout) -> Started:
        return _started(ctx, payout.account, payout.id)

    def refund(self, ctx: Any, refund: Refund) -> Started:
        return _started(ctx, refund.account, refund.id)

    def check(self, ctx: Any, payment: Check) -> Outcome | None:
        outcome = rules.outcome_in(payment.provider_ref)
        if outcome in ("", rules.SILENT):
            return None
        return Outcome(succeeded=outcome == rules.SUCCEED, id=payment.id, provider_ref=payment.provider_ref,
                       detail=DETAIL.get(outcome, ""))
