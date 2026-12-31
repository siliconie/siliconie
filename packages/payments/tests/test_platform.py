from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Forbidden, Invalid, NotFound

import test_payments as tp
from siliconie.payments.interface.providers import SUCCEEDED, Outcome
from siliconie.payments.models import Payment


class Staff(tp.Base):
    def setUp(self):
        super().setUp()
        self.treasurer, self.treasurer_token = self.person("Treasurer")
        self.grant_command(self.treasurer, "treasurer")

    def staff(self, operation, data=None, token=None):
        return self.call(operation, data or {}, token=token or self.treasurer_token, audience="platform")

    def paid(self, amount="15000"):
        self.fake.answer = SUCCEEDED
        try:
            return self.collect(amount=amount)
        finally:
            self.fake.answer = "sent"

    def test_staff_see_every_places_payments_and_one_in_full(self):
        charge, waiting = self.paid(), self.collect(amount="2000")
        items = self.staff("payments.platform.list")["items"]
        self.assertEqual([x["id"] for x in items], [waiting["id"], charge["id"]])
        self.assertEqual({x["place"] for x in items}, {self.org["id"]})
        self.assertEqual([x["id"] for x in self.staff("payments.platform.list", {"status": "succeeded"})["items"]],
                         [charge["id"]])
        self.assertEqual(self.staff("payments.platform.list", {"provider": "card_co"})["items"], [])
        shown = self.staff("payments.platform.show", {"id": charge["id"]})
        self.assertEqual((shown["place"], shown["refundable"], shown["refunds"]), (self.org["id"], "15000.00", []))
        with self.assertRaises(NotFound):
            self.staff("payments.platform.show", {"id": self.org["id"]})

    def test_staff_search_sort_and_add_up_every_places_payments(self):
        big = self.paid("15000")
        small = self.paid("5000")
        waiting = self.collect(amount="2000", account="0755 000 111", description="Neema Juma school fees")
        out = self.staff("payments.platform.search", {"sort": "amount", "order": "asc"})
        self.assertEqual(([x["id"] for x in out["items"]], out["total"]), ([waiting["id"], small["id"], big["id"]], 3))
        self.assertTrue(all(x["place_name"] for x in out["items"]))
        by_name = self.staff("payments.platform.search", {"text": "neema"})["items"]
        self.assertEqual([x["id"] for x in by_name], [waiting["id"]])
        by_phone = self.staff("payments.platform.search", {"text": "0755000111"})["items"]
        self.assertEqual([x["id"] for x in by_phone], [waiting["id"]])
        by_place = self.staff("payments.platform.search", {"text": self.org["name"][:4]})
        self.assertEqual(by_place["total"], 3)
        paged = self.staff("payments.platform.search", {"sort": "amount", "order": "desc", "limit": 1, "offset": 1})
        self.assertEqual(([x["id"] for x in paged["items"]], paged["total"]), ([small["id"]], 3))
        self.assertEqual(self.staff("payments.platform.search", {"least": "4000", "most": "6000"})["total"], 1)
        with self.assertRaises(Invalid):
            self.staff("payments.platform.search", {"sort": "colour"})
        sums = self.staff("payments.platform.insights", {})
        self.assertEqual({(x["status"], x["count"]) for x in sums["by_status"]}, {("succeeded", 2), ("sent", 1)})
        self.assertEqual(sums["top_places"][0]["amount"], "20000.00")
        self.assertEqual(sums["top_places"][0]["place"], self.org["id"])
        self.assertEqual(sum(x["count"] for x in sums["by_purpose"]), 2)

    def test_staff_give_money_back_for_a_place_and_ask_the_provider_again(self):
        charge = self.paid()
        r = self.staff("payments.platform.refund", {"id": charge["id"], "amount": "4000"})
        self.assertEqual((r["kind"], r["refund_of"], r["amount"], r["place"]),
                         ("refund", charge["id"], "4000.00", self.org["id"]))
        self.assertEqual(r["description"], "Refunded by platform staff")
        self.assertEqual(self.manage("payments.place.show", {"id": charge["id"]})["refundable"], "11000.00")
        self.fake.status = Outcome(succeeded=True)
        checked = self.staff("payments.platform.check", {"id": r["id"]})
        self.assertEqual(checked["status"], "succeeded")

    def test_the_report_adds_up_what_came_and_went_and_what_waits(self):
        self.paid("15000")
        self.paid("5000")
        old = self.collect(amount="1000")
        Payment.objects.filter(id=old["id"]).update(created_at=timezone.now() - timedelta(hours=2))
        self.collect(amount="3000")  # waiting, but not for long yet
        out = self.staff("payments.platform.report", {"days": 7})
        charges = [x for x in out["by_kind"] if x["kind"] == "charge"][0]
        self.assertEqual((charges["count"], charges["succeeded"], charges["amount"], charges["in"]),
                         (4, 2, "20000.00", "20000.00"))
        self.assertEqual([x["id"] for x in out["attention"]["waiting"]], [old["id"]])
        self.assertEqual(out["attention"]["waiting_count"], 1)
        self.assertEqual(sum(x["count"] for x in out["by_day"]), 4)
        with self.assertRaises(Invalid):
            self.staff("payments.platform.report", {"days": 0})

    def test_a_test_payment_goes_to_the_platforms_own_place(self):
        out = self.staff("payments.platform.try", {"amount": "500", "account": "0712 345 678"})
        self.assertEqual((out["place"], out["amount"], out["purpose"]), (str(self.root.id), "500.00",
                                                                          "payments.platform.try"))

    def test_only_platform_staff_reach_these(self):
        for op, data in (("payments.platform.list", {}), ("payments.platform.report", {}),
                         ("payments.platform.try", {"amount": "500", "account": "0712345678"})):
            with self.assertRaises(Forbidden):
                self.staff(op, data, token=self.boss_token)


class Rules(Staff):
    def test_staff_write_the_platforms_rules_and_a_business_its_own(self):
        shown = self.staff("payments.platform.routes.show")
        self.assertEqual((shown["platform"], shown["own"]), ([], []))
        self.assertIn("pos.sale", [p["purpose"] for p in shown["purposes"]])
        self.assertEqual([p["name"] for p in shown["providers"]], ["fake_pay", "card_co"])
        out = self.staff("payments.platform.routes.set", {"rules": [
            {"purpose": "*", "kind": "charge", "method": "card", "providers": ["card_co"]}]})
        self.assertEqual(out["platform"][0]["providers"], ["card_co"])
        mine = [{"purpose": "*", "kind": "*", "method": "mobile_money", "providers": ["fake_pay"]}]
        out = self.staff("payments.platform.routes.set", {"rules": mine, "place": self.org["id"]})
        self.assertEqual((out["own"], len(out["platform"])), (mine, 1))
        self.assertEqual(self.collect()["provider"], "fake_pay")
        with self.assertRaises(Invalid) as caught:
            self.staff("payments.platform.routes.set", {"rules": [
                {"purpose": "*", "kind": "*", "method": "*", "providers": ["nobody_pay"]}]})
        self.assertEqual(caught.exception.fields, {"rules": "rule_provider_unknown"})
        self.staff("payments.platform.routes.set", {"rules": [], "place": self.org["id"]})
        self.assertEqual(self.staff("payments.platform.routes.show", {"place": self.org["id"]})["own"], [])
        with self.assertRaises(Forbidden):
            self.call("payments.platform.routes.set", {"rules": []}, token=self.boss_token, audience="platform")
