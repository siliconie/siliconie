"""For packages that move money: implement ``Provider`` and register it as a plug-in.

    from siliconie.kernel import plugin
    from siliconie.payments.interface.providers import Declined, NotSetUp, Outcome, Provider, Started

    @plugin("my_pay")
    class MyPay(Provider):
        label = "My Pay"
        methods = ("mobile_money",)
        currencies = ("TZS",)
        payouts = True
        callbacks = True

        def ready(self, ctx):
            return bool(ctx.settings("my_pay.client_id"))

        def collect(self, ctx, charge):
            ...  # send charge.id as your reference; raise Declined for a payment the service will never take
            return Started(provider_ref=their_id)

        def pay_out(self, ctx, payout): ...

        def receive(self, ctx, incoming):  # at /hooks/payments.my_pay; check it really comes from them
            return [Outcome(succeeded=True, id=body["reference"])]

List the class in your manifest's ``plugins``, with the settings and secrets it reads.
"""
from ..application.ports import (Charge, Check, Declined, Gate, NotSetUp, Outcome, Payout, Provider, Refund,
                                  Started)
from ..domain.entities import BANK, CARD, FAILED, MOBILE_MONEY, SENT, SUCCEEDED

__all__ = ["BANK", "CARD", "Charge", "Check", "Declined", "FAILED", "Gate", "MOBILE_MONEY", "NotSetUp", "Outcome",
           "Payout", "Provider", "Refund", "SENT", "SUCCEEDED", "Started"]
