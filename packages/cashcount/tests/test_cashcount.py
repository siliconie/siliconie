from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import CashCountTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


class Layers(LayerTests):
    package = "siliconie.cashcount"


class Attacks(AttackTests):
    packages = ["cashcount"]


class Counting(CashCountTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.church = self.owner("Pastor")
        self.signers = {}
        for name in ("Baraka", "Chausiku"):
            self.signers[name] = self.person(name)
            self.join(self.signers[name], self.church)
            self.grant(self.signers[name], "cash_signer", self.church)
        self.tithe = self.call("giving.fund.set", {"name": "Tithe", "category": "tithe"}, self.boss, self.church)
        self.offering = self.call("giving.fund.set", {"name": "Offering"}, self.boss, self.church)
        self.year = timezone.now().astimezone(DAR).year

    def manage(self, op, data, by=None):
        return self.call(f"cashcount.{op}", data, by or self.boss, self.church)

    def sign(self, name, op, data):
        return self.manage(op, data, self.signers[name])

    def lines(self):
        return [{"target": "giving.fund", "target_id": self.tithe["id"], "denominations": {"10000": 3, "5000": 2}},
                {"target": "giving.fund", "target_id": self.offering["id"], "amount": "12500", "label": "Plate"}]

    def test_a_sheet_posts_only_once_others_sign_it_off(self):
        where = self.manage("destinations", {})["items"]
        self.assertEqual([(d["key"], len(d["options"])) for d in where], [("giving.fund", 2)])
        s = self.manage("sheet.make", {"title": "Sunday service", "lines": self.lines()})
        self.assertEqual((s["number"], s["total"], s["status"]), (f"CS-{self.year}-0001", "52500.00", "draft"))
        self.assertEqual([x["label"] for x in s["lines"]], ["Tithe", "Plate"])
        with self.assertRaises(Conflict):
            self.sign("Baraka", "sheet.sign", {"id": s["id"]})
        self.manage("sheet.submit", {"id": s["id"]})
        with self.assertRaises(Conflict) as err:
            self.manage("sheet.sign", {"id": s["id"]})
        self.assertEqual(err.exception.code, "counter_cannot_sign")
        self.assertEqual(self.sign("Baraka", "sheet.sign", {"id": s["id"]})["status"], "submitted")
        with self.assertRaises(Conflict) as err:
            self.sign("Baraka", "sheet.sign", {"id": s["id"]})
        self.assertEqual(err.exception.code, "signed_already")
        self.assertEqual(self.call("giving.gift.list", {}, self.boss, self.church)["items"], [])
        done = self.sign("Chausiku", "sheet.sign", {"id": s["id"], "note": "Checked"})
        self.assertEqual((done["status"], len(done["signoffs"])), ("signed_off", 2))
        gifts = self.call("giving.gift.list", {}, self.boss, self.church)["items"]
        self.assertEqual(sorted((g["fund_name"], g["amount"], g["anonymous"], g["reference"]) for g in gifts),
                         [("Offering", "12500.00", True, s["number"]), ("Tithe", "40000.00", True, s["number"])])
        self.assertTrue(all(g["receipt_number"] for g in gifts))
        self.manage("sheet.void", {"id": s["id"], "reason": "Counted the wrong bag"})
        gifts = self.call("giving.gift.list", {}, self.boss, self.church)["items"]
        self.assertEqual({g["status"] for g in gifts}, {"voided"})
        with self.assertRaises(Forbidden):  # signers can't void
            self.sign("Baraka", "sheet.void", {"id": s["id"], "reason": "x"})

    def test_checks_and_sending_a_sheet_back(self):
        with self.assertRaises(Invalid):
            self.manage("sheet.make", {"title": "Bad", "lines": [{"amount": "1000", "denominations": {"500": 1}}]})
        with self.assertRaises(Invalid):
            self.manage("sheet.make", {"title": "Bad", "lines": [{"target": "giving.fund", "target_id": "nope",
                                                                  "amount": "1"}]})
        empty = self.manage("sheet.make", {"title": "Empty"})
        with self.assertRaises(Conflict) as err:
            self.manage("sheet.submit", {"id": empty["id"]})
        self.assertEqual(err.exception.code, "count_sheet_is_empty")
        s = self.manage("sheet.make", {"title": "Midweek", "lines": self.lines()})
        self.manage("sheet.submit", {"id": s["id"]})
        self.sign("Baraka", "sheet.sign", {"id": s["id"]})
        back = self.sign("Chausiku", "sheet.send_back", {"id": s["id"], "reason": "Recount the coins"})
        self.assertEqual((back["status"], back["signoffs"], back["returned_reason"]),
                         ("draft", [], "Recount the coins"))
        self.assertTrue(Notification.objects.filter(
            recipient_id=self.boss.id, title=f"Count sheet {s['number']} was sent back: Recount the coins").exists())
        changed = self.manage("sheet.change", {"id": s["id"], "lines": self.lines()[:1]})
        self.assertEqual(changed["total"], "40000.00")
        boss, other = self.owner("Other pastor")
        with self.assertRaises(NotFound):
            self.call("cashcount.sheet.show", {"id": s["id"]}, boss, other)
