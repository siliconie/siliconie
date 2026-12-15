from decimal import Decimal
from unittest import mock
from uuid import uuid4

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.payments.application.events import PaymentFailed, PaymentSucceeded
from siliconie.settlement.interface import api as settlement
from siliconie.settlement.interface.manage import PAY, READ

COD, FEE = "logistics.cash_on_delivery", "logistics.delivery_fee"


class Layers(LayerTests):
    package = "siliconie.settlement"


class Attacks(AttackTests):
    packages = ["settlement"]


class Settlement(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.carrier, self.shop = self.directory.add(), self.directory.add()
        self.token, self.boss = self.auth.issue()
        for place in (self.carrier, self.shop):
            for p in (READ, PAY):
                self.grants.grant(self.boss, p, place)

    def op(self, operation, data=None, place=None):
        return self.call(operation, data, token=self.token, container=place or self.carrier).data

    def owe(self, payer, payee, amount, kind=COD, source=None):
        return settlement.owe(payer.id, payee.id, amount, "TZS", kind, source_type="logistics.shipment",
                              source_id=source or uuid4())

    def test_what_places_owe_each_other_nets_off(self):
        self.owe(self.carrier, self.shop, "25000")
        self.owe(self.carrier, self.shop, "10000")
        self.owe(self.shop, self.carrier, "3000", FEE)
        mine = self.op("settlement.balance.list")
        self.assertEqual([(b["place"], b["owed"], b["entries"]) for b in mine], [(str(self.shop.id), "32000.00", 3)])
        theirs = self.op("settlement.balance.list", place=self.shop)
        self.assertEqual(theirs[0]["owed"], "-32000.00")
        self.assertEqual(len(self.op("settlement.entry.list", {"other": str(self.shop.id)})["items"]), 3)

    def test_once_per_kind_and_source_and_withdrawn_before_payout(self):
        s = uuid4()
        self.assertIsNotNone(self.owe(self.carrier, self.shop, "100", source=s))
        self.assertIsNone(self.owe(self.carrier, self.shop, "100", source=s))
        self.assertIsNotNone(self.owe(self.shop, self.carrier, "10", FEE, source=s))
        self.assertIsNone(settlement.owe(self.shop.id, self.shop.id, "1", "TZS", COD))
        self.assertEqual(settlement.withdraw("logistics.shipment", s, COD), 1)
        self.assertEqual(settlement.balances(self.shop.id)[0]["owed"], Decimal("10.00"))  # the shop owes the fee
        for amount in ("0", "-5", "abc"):
            with self.assertRaises(Invalid):
                self.owe(self.carrier, self.shop, amount)

    def test_paying_by_hand_clears_the_balance(self):
        self.owe(self.carrier, self.shop, "25000")
        self.owe(self.shop, self.carrier, "3000", FEE)
        with self.assertRaises(Conflict):  # the shop owes nothing: it is owed
            self.op("settlement.payout.create", {"other": str(self.carrier.id), "currency": "TZS", "method": "cash"},
                    place=self.shop)
        paid = self.op("settlement.payout.create", {"other": str(self.shop.id), "currency": "TZS", "method": "bank",
                                                    "reference": "NMB 123"})
        self.assertEqual((paid["amount"], paid["status"], paid["entries"]), ("22000.00", "paid", 2))
        self.assertEqual(self.op("settlement.balance.list"), [])
        self.assertEqual([p["id"] for p in self.op("settlement.payout.list", place=self.shop)["items"]], [paid["id"]])
        with self.assertRaises(Conflict):
            self.op("settlement.payout.create", {"other": str(self.shop.id), "currency": "TZS", "method": "cash"})
        self.assertEqual(settlement.withdraw("logistics.shipment", "nothing"), 0)

    def test_mobile_money_counts_when_payments_says_so(self):
        self.owe(self.carrier, self.shop, "5000")
        payment = uuid4()
        with mock.patch("siliconie.payments.interface.api.pay_out",
                        return_value={"id": payment, "status": "sent"}) as sent:
            p = self.op("settlement.payout.create", {"other": str(self.shop.id), "currency": "TZS",
                                                     "method": "mobile_money", "account": "+255712000000"})
        self.assertEqual((p["status"], sent.call_args.kwargs["purpose"]), ("pending", "settlement.payout"))
        self.assertEqual(self.op("settlement.balance.list"), [])  # on its way: no longer open
        failed = PaymentFailed(payment=payment, container=self.carrier.id, kind="payout", amount="5000.00",
                               currency="TZS", purpose="settlement.payout", reference=str(p["id"]))
        self.deliver_event(failed)
        self.assertEqual(self.op("settlement.payout.show", {"id": str(p["id"])})["status"], "failed")
        self.assertEqual(self.op("settlement.balance.list")[0]["owed"], "5000.00")  # owed again
        again = uuid4()
        with mock.patch("siliconie.payments.interface.api.pay_out", return_value={"id": again, "status": "sent"}):
            p = self.op("settlement.payout.create", {"other": str(self.shop.id), "currency": "TZS",
                                                     "method": "mobile_money", "account": "+255712000000"})
        self.deliver_event(PaymentSucceeded(payment=again, container=self.carrier.id, kind="payout",
                                            amount="5000.00", currency="TZS", method="mobile_money", provider="t",
                                            purpose="settlement.payout", reference=str(p["id"])))
        self.assertEqual(self.op("settlement.payout.show", {"id": str(p["id"])})["status"], "paid")

    def test_another_places_payouts_cannot_be_reached(self):
        self.owe(self.carrier, self.shop, "100")
        p = self.op("settlement.payout.create", {"other": str(self.shop.id), "currency": "TZS", "method": "cash"})
        elsewhere = self.directory.add()
        self.grants.grant(self.boss, READ, elsewhere)
        with self.assertRaises(NotFound):
            self.op("settlement.payout.show", {"id": str(p["id"])}, place=elsewhere)

    def deliver_event(self, event):
        from siliconie.settlement.application import ledger

        with system_context(self.carrier.id) as ctx:
            (ledger.payment_failed if isinstance(event, PaymentFailed) else ledger.payment_succeeded)(ctx, event)
