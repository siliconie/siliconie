import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import LayerTests

from siliconie.affiliates.domain import entities as e
from siliconie.affiliates.domain import rules
from siliconie.affiliates.infrastructure import models as m
from support import CommerceTestCase

D = Decimal
NOW = timezone.now()


class Layers(LayerTests):
    package = "siliconie.affiliates"


class Rules(SimpleTestCase):
    def test_a_referral_counts_only_for_orders_placed_after_it_and_paid_before_it_ends(self):
        ref = e.Referral(id=uuid4(), container_id=uuid4(), buyer=uuid4(), affiliate_id=uuid4(), at=NOW,
                         expires_at=NOW + timedelta(days=30))
        self.assertTrue(rules.counts(ref, NOW + timedelta(minutes=1), NOW + timedelta(days=2)))
        self.assertFalse(rules.counts(ref, NOW - timedelta(minutes=1), NOW + timedelta(days=2)))
        self.assertFalse(rules.counts(ref, NOW + timedelta(minutes=1), NOW + timedelta(days=31)))
        self.assertFalse(rules.counts(None, NOW, NOW))

    def test_refunds_shrink_what_is_owed_and_a_cancellation_takes_it_all(self):
        self.assertEqual(rules.earned(D("2000"), D("10")), D("200.00"))
        self.assertEqual(rules.owed_now(D("2000"), D("500"), False, D("200")), D("150.00"))
        self.assertEqual(rules.owed_now(D("2000"), D("2000"), False, D("200")), D("0.00"))
        self.assertEqual(rules.owed_now(D("2000"), D("0"), True, D("200")), D("0"))

    def test_rates_and_codes_must_make_sense(self):
        for bad in ("0", "95", "x"):
            with self.assertRaises(Exception):
                rules.percent(bad)
        self.assertEqual(rules.code(" ab-12 "), "AB-12")
        self.assertEqual(len(rules.new_code()), 8)


class Program(CommerceTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")  # the affiliate
        self.juma, self.juma_token = self.person("Juma")  # a buyer she sends

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def as_(self, token, operation, data=None):
        return self.call(operation, data, token=token)

    def item(self, title="Soda", price="1000"):
        made = self.manage("inventory.item.create", {"title": title, "base_price": price, "tracked": True,
                                                     "opening": "50"})
        return self.manage("inventory.item.publish", {"id": made["id"]})

    def buy(self, token, item, quantity="2", key="k1"):
        self.as_(token, "commerce.cart.add", {"variant": item["variants"][0]["id"], "quantity": quantity})
        return self.as_(token, "commerce.checkout", {"key": key})["orders"][0]

    def pay(self, order):
        return self.manage("billing.payment.record", {"invoice": order["invoice"], "method": "cash",
                                                      "amount": order["total"]})

    def program(self, **given):
        return self.manage("affiliates.program.set", {"percent": "10", "hold_days": 7, **given})["program"]

    def commissions(self, **given):
        return self.manage("affiliates.commission.list", given)["items"]

    def mature_now(self, commission):
        m.Commission.objects.filter(id=commission["id"]).update(matures_at=timezone.now() - timedelta(seconds=1))
        self.as_system("affiliates.commission.mature", {"id": commission["id"]}, container=self.org["id"])

    def test_a_referred_buyer_s_paid_order_earns_a_commission_that_waits_then_is_paid_out(self):
        soda = self.item()
        self.assertEqual(self.program()["percent"], "10.00")
        mine = self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"],
                                                             "payout_note": "M-Pesa 0700000001"})
        self.assertEqual(mine["status"], "approved")
        code = mine["code"]
        self.assertEqual(self.call("affiliates.click", {"code": code.lower()}),
                         {"valid": True, "place": self.org["id"]})
        self.assertEqual(self.call("affiliates.click", {"code": "NOPE-NOPE"})["valid"], False)
        self.assertTrue(self.as_(self.juma_token, "affiliates.referral.attribute", {"code": code})["attributed"])
        self.assertFalse(self.as_(self.asha_token, "affiliates.referral.attribute", {"code": code})["attributed"])
        order = self.buy(self.juma_token, soda)
        self.assertEqual(self.commissions(), [])  # nothing before it is paid
        self.pay(order)
        found = self.commissions()
        self.assertEqual([(c["amount"], c["status"], c["order_number"]) for c in found],
                         [("200.00", "pending", order["number"])])
        with self.assertRaises(Conflict) as caught:
            self.manage("affiliates.payout.record", {"affiliate": mine["id"], "currency": "TZS", "method": "cash"})
        self.assertEqual(caught.exception.code, "nothing_to_pay")  # still waiting out returns
        self.mature_now(found[0])
        self.assertEqual(self.commissions()[0]["status"], "approved")
        listed = self.manage("affiliates.affiliate.list")["items"][0]
        self.assertEqual((listed["name"], listed["clicks"], listed["payout_note"]),
                         ("Asha", 1, "M-Pesa 0700000001"))
        self.assertEqual(listed["totals"], [{"currency": "TZS", "pending": "0.00", "owed": "200.00", "paid": "0.00"}])
        paid = self.manage("affiliates.payout.record", {"affiliate": mine["id"], "currency": "tzs",
                                                        "method": "mobile_money", "reference": "QX12"})
        self.assertEqual((paid["amount"], paid["commissions"]), ("200.00", 1))
        self.assertEqual(self.commissions()[0]["status"], "paid")
        seen = self.as_(self.asha_token, "affiliates.mine")["items"][0]
        self.assertEqual((seen["referrals"], seen["totals"][0]["paid"], seen["place_name"]), (1, "200.00", "Boss Co"))
        self.assertNotIn("person", seen)
        earned = self.as_(self.asha_token, "affiliates.earnings", {"place": self.org["id"]})["items"]
        self.assertNotIn("order", earned[0])
        # A refund after the payout is taken off the next one.
        self.manage("commerce.refund.record", {"order": order["id"], "amount": "1000", "method": "cash"})
        rows = sorted(self.commissions(), key=lambda c: c["adjustment"])
        self.assertEqual([(c["amount"], c["status"], c["adjustment"]) for c in rows],
                         [("200.00", "paid", False), ("-100.00", "approved", True)])
        with self.assertRaises(Conflict):
            self.manage("affiliates.payout.record", {"affiliate": mine["id"], "currency": "TZS", "method": "cash"})

    def test_refunds_before_payout_shrink_it_and_a_cancelled_order_earns_nothing(self):
        soda = self.item()
        self.program(hold_days=0)
        code = self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"]})["code"]
        self.as_(self.juma_token, "affiliates.referral.attribute", {"code": code})
        first = self.buy(self.juma_token, soda, key="a")
        self.pay(first)
        self.assertEqual(self.commissions()[0]["status"], "approved")  # no wait: due at once
        self.manage("commerce.refund.record", {"order": first["id"], "amount": "500", "method": "cash"})
        self.assertEqual(self.commissions()[0]["amount"], "150.00")
        second = self.buy(self.juma_token, soda, quantity="1", key="b")
        self.pay(second)
        self.manage("commerce.order.call_off", {"id": second["id"], "reason": "Out of stock"})
        by_order = {c["order"]: c for c in self.commissions()}
        self.assertEqual((by_order[second["id"]]["status"], by_order[second["id"]]["amount"]), ("reversed", "0.00"))

    def test_an_order_placed_before_the_code_or_after_it_expired_earns_nothing(self):
        soda = self.item()
        self.program(window_days=1)
        code = self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"]})["code"]
        early = self.buy(self.juma_token, soda, key="early")
        self.as_(self.juma_token, "affiliates.referral.attribute", {"code": code})
        self.pay(early)
        self.assertEqual(self.commissions(), [])
        m.Referral.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        later = self.buy(self.juma_token, soda, key="later")
        self.pay(later)
        self.assertEqual(self.commissions(), [])

    def test_a_closed_program_asks_the_place_and_the_place_may_suspend_or_refuse(self):
        soda = self.item()
        self.program(open=False, hold_days=0)
        mine = self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"]})
        self.assertEqual(mine["status"], "pending")
        self.assertFalse(self.as_(self.juma_token, "affiliates.referral.attribute", {"code": mine["code"]})[
            "attributed"])  # not approved yet
        decided = self.manage("affiliates.affiliate.decide", {"id": mine["id"], "status": "approved",
                                                              "percent": "20"})
        self.assertEqual((decided["status"], decided["percent"]), ("approved", "20.00"))
        self.as_(self.juma_token, "affiliates.referral.attribute", {"code": mine["code"]})
        order = self.buy(self.juma_token, soda)
        self.pay(order)
        found = self.commissions()[0]
        self.assertEqual(found["amount"], "400.00")  # her own rate
        refused = self.manage("affiliates.commission.reject", {"id": found["id"], "note": "Own family"})
        self.assertEqual((refused["status"], refused["note"]), ("rejected", "Own family"))
        with self.assertRaises(Conflict):
            self.manage("affiliates.commission.reject", {"id": found["id"]})
        self.manage("affiliates.affiliate.decide", {"id": mine["id"], "status": "suspended"})
        with self.assertRaises(Conflict) as caught:
            self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"]})
        self.assertEqual(caught.exception.code, "affiliate_suspended")

    def test_only_the_place_s_staff_run_it_and_nobody_joins_a_place_without_one(self):
        with self.assertRaises(Conflict):
            self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"]})
        self.assertEqual(self.call("affiliates.program", {"place": self.org["id"]}), {"program": None})
        self.program(terms="Share fairly")
        self.assertEqual(self.call("affiliates.program", {"place": self.org["id"]})["program"]["terms"],
                         "Share fairly")
        for bad in ({"percent": "0"}, {"window_days": 0}, {"hold_days": 500}):
            with self.assertRaises(Invalid):
                self.manage("affiliates.program.set", bad)
        mine = self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"]})
        with self.assertRaises(Exception):
            self.call("affiliates.affiliate.list", {}, token=self.asha_token, container=self.org["id"],
                      audience="manage")
        other, other_token, elsewhere = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("affiliates.affiliate.decide", {"id": mine["id"], "status": "suspended"}, token=other_token,
                      container=elsewhere["id"], audience="manage")

    def test_what_a_person_did_is_exported_and_forgotten(self):
        soda = self.item()
        self.program()
        code = self.as_(self.asha_token, "affiliates.join", {"place": self.org["id"], "payout_note": "Bank"})["code"]
        self.as_(self.juma_token, "affiliates.referral.attribute", {"code": code})
        self.pay(self.buy(self.juma_token, soda))
        kept = next(x for x in personal_data.all() if x.name == "affiliates.records")  # as the kernel calls it
        here = self.ctx(self.asha, self.org["id"])
        out = kept.export(here, self.asha.id)
        self.assertEqual((out["affiliate_of"][0]["payout_note"], len(out["affiliate_of"][0]["commissions"])),
                         ("Bank", 1))
        self.assertEqual(len(kept.export(here, self.juma.id)["bought_through"]), 1)
        self.assertEqual((int(kept.erase(here, self.asha.id)), int(kept.erase(here, self.juma.id))), (1, 1))
        self.assertEqual(kept.export(here, self.asha.id)["affiliate_of"], [])
        self.assertEqual(kept.export(here, self.juma.id)["bought_through"], [])
        self.assertEqual(m.Referral.objects.count(), 0)
        self.assertEqual(m.Commission.objects.count(), 1)  # the place's books keep it, unnamed


class Fees(CommerceTestCase):
    """The platform's program on its fees: businesses people bring earn them part of the fees, into their wallet."""

    def setUp(self):
        super().setUp()
        self.staff, self.staff_token = self.person("Staff")
        self.grant_command(self.staff, "super_admin")
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")  # the affiliate
        self.juma, self.juma_token = self.person("Juma")  # brings a business

    def platform(self, operation, data=None):
        return self.call(operation, data, token=self.staff_token, container=self.root, audience="platform")

    def earn(self, place, fee="500.00", payment=None):
        from siliconie.affiliates.application import fees
        from siliconie.kernel.isolation import system_context

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(place) as ctx:
                found = fees.payment_succeeded(ctx, place, {"id": payment or uuid4(), "fee": fee,
                                                            "currency": "TZS", "reference": "P-1"})
        self.settle()
        return found

    def custody(self, fees="0"):
        from siliconie.kernel.isolation import system_context
        from siliconie.payments.application import ledger as books
        from siliconie.payments.domain import ledger as g

        with system_context(self.root.id) as ctx:
            books.set_custody(ctx, self.root.id, True)
            if D(fees):
                books.post(ctx, f"test:fees:{uuid4()}", g.PAYMENT, "TZS",
                           [(books.at_provider(ctx, "test", "TZS"), -D(fees)),
                            (books.platform(ctx, g.FEES, "TZS"), D(fees))])

    def wallet(self):
        found = self.call("wallet.list", token=self.asha_token)["items"]
        return found[0]["balance"] if found else None

    def test_a_business_a_person_brings_earns_its_affiliate_part_of_the_fees(self):
        program = self.platform("affiliates.program.set", {"percent": "20", "on_fees": True, "earn_days": 365,
                                                           "hold_days": 0})["program"]
        self.assertEqual((program["on_fees"], program["earn_days"]), (True, 365))
        with self.assertRaises(Invalid):  # a business's own program cannot earn on the platform's fees
            self.call("affiliates.program.set", {"percent": "5", "on_fees": True}, token=self.boss_token,
                      container=self.org["id"], audience="manage")
        code = self.call("affiliates.join", {}, token=self.asha_token)["code"]  # the platform: where the call is made
        self.assertTrue(self.call("affiliates.referral.attribute", {"code": code}, token=self.juma_token)["attributed"])
        shop = self.workspace(self.juma_token, name="Juma Shop")
        places = self.platform("affiliates.place.list")["items"]
        self.assertEqual([(p["place"], p["place_name"]) for p in places], [(shop["id"], "Juma Shop")])
        self.assertIsNone(self.earn(self.org["id"]))  # nobody brought Boss's business
        payment = uuid4()
        made = self.earn(shop["id"], payment=payment)
        self.assertEqual((made.amount, made.source, str(made.business)), (D("100.00"), "fee", shop["id"]))
        self.assertIsNone(self.earn(shop["id"], payment=payment))  # once per payment
        self.assertIsNone(self.earn(shop["id"], fee="0"))
        rows = self.platform("affiliates.commission.list")["items"]
        self.assertEqual([(c["amount"], c["status"], c["business_name"]) for c in rows],
                         [("100.00", "approved", "Juma Shop")])
        mine = self.call("affiliates.mine", token=self.asha_token)["items"][0]
        self.assertEqual((mine["places"], mine["referrals"]), (1, 1))
        # Staff say who brought a business that signed up without the link.
        referred = self.platform("affiliates.place.refer", {"place": self.org["id"], "code": code})
        self.assertEqual(referred["place_name"], "Boss Co")
        self.assertIsNotNone(self.earn(self.org["id"]))
        with self.assertRaises(Invalid):
            self.platform("affiliates.place.refer", {"place": str(self.root.id), "code": code})

    def test_commissions_go_into_the_wallet_once_wallets_hold_money(self):
        self.platform("affiliates.program.set", {"percent": "20", "on_fees": True, "hold_days": 0,
                                                 "to_wallet": True})
        joined = self.call("affiliates.join", {"place": str(self.root.id)}, token=self.asha_token)
        self.call("affiliates.referral.attribute", {"code": joined["code"]}, token=self.juma_token)
        shop = self.workspace(self.juma_token, name="Juma Shop")
        self.earn(shop["id"])  # wallets are not open yet: it waits, owed
        self.assertEqual([c["status"] for c in self.platform("affiliates.commission.list")["items"]], ["approved"])
        self.assertIsNone(self.wallet())
        self.custody()
        with self.assertRaises(Invalid) as caught:  # the platform's fees hold nothing yet
            self.platform("affiliates.payout.record", {"affiliate": joined["id"], "currency": "TZS",
                                                       "method": "wallet"})
        self.assertEqual(caught.exception.fields, {"amount": "insufficient_balance"})
        self.custody(fees="1000")
        paid = self.platform("affiliates.payout.record", {"affiliate": joined["id"], "currency": "TZS",
                                                          "method": "wallet"})
        self.assertEqual((paid["amount"], paid["method"]), ("100.00", "wallet"))
        self.assertEqual(self.wallet(), "100.00")
        self.earn(shop["id"], fee="250.00")  # from now on it goes in by itself
        self.assertEqual(self.wallet(), "150.00")
        self.assertEqual(sorted(c["status"] for c in self.platform("affiliates.commission.list")["items"]),
                         ["paid", "paid"])
