from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import RemittancesTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


class Layers(LayerTests):
    package = "siliconie.remittances"


class Attacks(AttackTests):
    packages = ["remittances"]


class Remitting(RemittancesTestCase):
    def setUp(self):
        super().setUp()
        from siliconie.container.application import kinds

        kinds.ensure("deanery", "Deanery", parents=["organisation"])
        kinds.ensure("parish", "Parish", parents=["deanery"])
        self.bishop, self.diocese = self.owner("Bishop")
        self.deanery = self.call("container.child.create", {"kind": "deanery", "name": "North deanery"}, self.bishop,
                                 self.diocese)
        self.parish = self.call("container.child.create", {"kind": "parish", "name": "St Paul"}, self.bishop,
                                self.deanery)
        self.priest = self.person("Priest")
        self.join(self.priest, self.parish)
        self.grant(self.priest, "owner", self.parish)
        self.dean = self.person("Dean")
        self.join(self.dean, self.deanery)
        self.grant(self.dean, "owner", self.deanery)
        self.month = timezone.now().astimezone(DAR).strftime("%Y-%m")
        tithe = self.call("giving.fund.set", {"name": "Tithe", "category": "tithe"}, self.priest, self.parish)
        offering = self.call("giving.fund.set", {"name": "Offering", "category": "offering"}, self.priest,
                             self.parish)
        for fund, amount in ((tithe, "300000"), (tithe, "200000"), (offering, "150000")):
            self.call("giving.gift.record", {"fund": fund["id"], "amount": amount}, self.priest, self.parish)

    def rule(self, by, place, **given):
        return self.call("remittances.rule.set", {"basis": "giving.category", **given}, by, place)

    def parish_call(self, op, data):
        return self.call(f"remittances.{op}", data, self.priest, self.parish)

    def test_a_parish_owes_each_place_above_from_its_own_income(self):
        bases = self.call("remittances.bases", {}, self.bishop, self.diocese)["items"]
        self.assertIn("tithe", [v["value"] for v in bases[0]["values"]])
        self.rule(self.bishop, self.diocese, name="Diocese tithe", basis_value="tithe", percent="10",
                  applies_to="descendants")
        self.rule(self.bishop, self.diocese, name="Only just below", basis_value="offering", percent="50")
        self.rule(self.dean, self.deanery, name="Deanery offering", basis_value="offering", percent="20")
        owed = {x["recipient_name"]: x for x in self.parish_call("owed", {"month": self.month})["items"]}
        self.assertEqual(set(owed), {"North deanery", "Bishop Co"})
        self.assertEqual(owed["Bishop Co"]["total_due"], "50000.00")  # 10% of 500,000 in tithes
        self.assertEqual(owed["North deanery"]["total_due"], "30000.00")  # 20% of 150,000 in offerings
        with self.assertRaises(Invalid):
            self.rule(self.bishop, self.diocese, name="Bad", basis_value="tithe", percent="120")

        r = self.parish_call("remittance.prepare", {"recipient": str(self.diocese["id"]), "month": self.month})
        self.assertEqual((r["status"], r["total_due"], r["lines"][0]["income"]), ("draft", "50000.00", "500000.00"))
        with self.assertRaises(Conflict):
            self.parish_call("remittance.prepare", {"recipient": str(self.diocese["id"]), "month": self.month})
        self.parish_call("remittance.submit", {"id": r["id"], "method": "bank_transfer", "reference": "BT-99"})
        incoming = self.call("remittances.received", {}, self.bishop, self.diocese)["items"]
        self.assertEqual([(x["from_name"], x["status"], x["paid_amount"]) for x in incoming],
                         [("St Paul", "submitted", "50000.00")])
        with self.assertRaises(NotFound):  # the dean can't answer what was sent to the diocese
            self.call("remittances.remittance.confirm", {"id": r["id"]}, self.dean, self.deanery)
        done = self.call("remittances.remittance.confirm", {"id": r["id"], "received_amount": "49000"},
                         self.bishop, self.diocese)
        self.assertEqual((done["status"], done["received_amount"]), ("confirmed", "49000.00"))
        self.assertTrue(Notification.objects.filter(recipient_id=self.priest.id,
                                                    title__startswith="Your remittance for").exists())
        with self.assertRaises(Conflict):
            self.parish_call("remittance.cancel", {"id": r["id"]})

    def test_a_disputed_remittance_is_worked_out_again(self):
        self.rule(self.dean, self.deanery, name="Deanery tithe", basis_value="tithe", percent="5")
        r = self.parish_call("remittance.prepare", {"recipient": str(self.deanery["id"]), "month": self.month})
        self.parish_call("remittance.submit", {"id": r["id"], "paid_amount": "20000", "method": "cash"})
        back = self.call("remittances.remittance.dispute", {"id": r["id"], "reason": "We received 20,000 not 25,000"},
                         self.dean, self.deanery)
        self.assertEqual(back["status"], "disputed")
        self.assertTrue(Notification.objects.filter(
            recipient_id=self.priest.id, title__endswith="We received 20,000 not 25,000").exists())
        tithe = [f for f in self.call("giving.fund.list", {}, self.priest, self.parish)["items"]
                 if f["name"] == "Tithe"][0]
        self.call("giving.gift.record", {"fund": tithe["id"], "amount": "100000"}, self.priest, self.parish)
        again = self.parish_call("remittance.recalculate", {"id": r["id"]})
        self.assertEqual((again["status"], again["total_due"]), ("draft", "30000.00"))
        self.assertEqual(self.parish_call("remittance.cancel", {"id": r["id"]})["status"], "cancelled")
        fresh = self.parish_call("remittance.prepare", {"recipient": str(self.deanery["id"]), "month": self.month})
        self.assertNotEqual(fresh["id"], r["id"])
        with self.assertRaises(Conflict) as err:
            self.parish_call("remittance.prepare", {"recipient": str(self.diocese["id"]), "month": self.month})
        self.assertEqual(err.exception.code, "nothing_owed_there")
        with self.assertRaises(Invalid):
            self.parish_call("remittance.prepare", {"recipient": str(self.deanery["id"]), "month": "2099-01"})
