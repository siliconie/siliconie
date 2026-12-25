from contextlib import ExitStack
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.giving.infrastructure import models as m
from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.payments.interface.providers import Provider, Started

from support import GivingTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


@plugin("till")
class Till(Provider):
    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer = "succeeded"

    def collect(self, ctx, charge):
        return Started(provider_ref=f"t-{str(charge.id)[:8]}", status=self.answer)


class Layers(LayerTests):
    package = "siliconie.giving"


class Attacks(AttackTests):
    packages = ["giving"]


class Giving(GivingTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.church = self.owner("Pastor")
        self.asha = self.person("Asha")
        self.join(self.asha, self.church)
        self.tithe = self.manage("fund.set", {"name": "Tithe", "code": "tth", "category": "tithe"})
        self.building = self.manage("fund.set", {"name": "Building", "category": "building", "online": False})
        self.year = timezone.now().astimezone(DAR).year

    def manage(self, op, data):
        return self.call(f"giving.{op}", data, self.boss, self.church)

    def member(self, op, data):
        return self.call(f"giving.{op}", data, self.asha, self.church, audience="member")

    def told(self, title):
        return Notification.objects.filter(recipient_id=self.asha.id, title=title).exists()

    def test_recording_gifts_gives_receipts_and_voids_never_reuse_them(self):
        a = self.manage("gift.record", {"fund": self.tithe["id"], "amount": "50000", "person": str(self.asha.id)})
        b = self.manage("gift.record", {"fund": self.building["id"], "amount": "20000", "method": "bank_transfer",
                                        "donor_name": "Mzee Juma", "reference": "TRX-1"})
        self.assertEqual((a["receipt_number"], b["receipt_number"]), (f"R-{self.year}-00001", f"R-{self.year}-00002"))
        self.assertTrue(self.told(f"Thank you for TZS 50000.00 to Tithe (receipt R-{self.year}-00001)"))
        self.assertEqual(self.manage("gift.void", {"id": b["id"], "reason": "Wrong fund"})["status"], "voided")
        c = self.manage("gift.record", {"fund": self.tithe["id"], "amount": "20000", "donor_name": "Mzee Juma"})
        self.assertEqual(c["receipt_number"], f"R-{self.year}-00003")
        with self.assertRaises(Conflict):
            self.manage("gift.void", {"id": b["id"], "reason": "Again"})
        totals = self.manage("totals", {})
        self.assertEqual((totals["total"], totals["gifts"], totals["givers"]), ("70000.00", 2, 1))
        self.assertEqual([(x["name"], x["amount"]) for x in totals["by_fund"]], [("Tithe", "70000.00")])
        with self.assertRaises(Invalid):
            self.manage("gift.record", {"fund": self.tithe["id"], "amount": "0"})
        with self.assertRaises(Invalid):
            self.manage("gift.record", {"fund": self.tithe["id"], "amount": "10",
                                        "given_on": (timezone.now() + timedelta(days=3)).date().isoformat()})
        with self.assertRaises(Invalid):
            self.manage("fund.set", {"name": "Tithe 2", "code": "TTH"})

    def test_giving_online_counts_once_the_payment_comes_through(self):
        self.assertEqual([f["name"] for f in self.member("funds", {})["items"]], ["Tithe"])
        g = self.member("give", {"fund": self.tithe["id"], "amount": "10000", "account": "+255712345678"})
        self.assertEqual((g["status"], g["receipt_number"]), ("recorded", f"R-{self.year}-00001"))
        with self.assertRaises(NotFound):  # not open to giving online
            self.member("give", {"fund": self.building["id"], "amount": "10000", "account": "+255712345678"})
        self.till.answer = "sent"
        wait = self.member("give", {"fund": self.tithe["id"], "amount": "5000", "account": "+255712345678"})
        self.assertEqual((wait["status"], wait["receipt_number"]), ("pending", ""))
        Job.objects.filter(operation="giving.gift.expire").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(m.Gift.objects.get(id=wait["id"]).status, "failed")
        self.assertEqual([x["amount"] for x in self.member("mine", {})["items"]], ["10000.00"])
        stranger = self.person("Stranger")
        self.assertEqual(self.call("giving.funds", {}, stranger, self.church, audience="member")["items"], [])
        with self.assertRaises(NotFound):
            self.call("giving.give", {"fund": self.tithe["id"], "amount": "1", "account": "+255712345678"},
                      stranger, self.church, audience="member")

    def test_pledges_follow_what_was_given(self):
        p = self.member("pledge", {"fund": self.building["id"], "total": "100000", "frequency": "monthly",
                                   "instalment": "25000"})
        self.assertEqual((p["given"], p["left"], p["status"]), ("0.00", "100000.00", "active"))
        self.manage("gift.record", {"fund": self.building["id"], "amount": "60000", "person": str(self.asha.id),
                                    "pledge": p["id"]})
        with self.assertRaises(Invalid):  # the pledge is for another fund
            self.manage("gift.record", {"fund": self.tithe["id"], "amount": "1", "person": str(self.asha.id),
                                        "pledge": p["id"]})
        self.manage("gift.record", {"fund": self.building["id"], "amount": "40000", "person": str(self.asha.id),
                                    "pledge": p["id"]})
        kept = self.member("pledges.mine", {})["items"][0]
        self.assertEqual((kept["given"], kept["left"], kept["status"]), ("100000.00", "0.00", "fulfilled"))
        self.assertTrue(self.told("You kept your pledge of 100000.00 to Building. Thank you!"))
        other = self.member("pledge", {"fund": self.tithe["id"], "total": "50000"})
        self.assertEqual(self.member("pledge.withdraw", {"id": other["id"]})["status"], "cancelled")
        with self.assertRaises(Conflict):
            self.member("pledge.withdraw", {"id": other["id"]})

    def test_statements_keep_what_they_said(self):
        with self.assertRaises(Conflict) as err:
            self.manage("statement.issue", {"person": str(self.asha.id), "year": self.year})
        self.assertEqual(err.exception.code, "nothing_given_that_year")
        for fund, amount in ((self.tithe, "30000"), (self.tithe, "20000"), (self.building, "15000")):
            self.manage("gift.record", {"fund": fund["id"], "amount": amount, "person": str(self.asha.id)})
        s = self.manage("statement.issue", {"person": str(self.asha.id), "year": self.year})
        self.assertEqual((s["number"], s["total"]), (f"GS-{self.year}-00001", "65000.00"))
        self.assertEqual([(x["name"], x["amount"], x["gifts"]) for x in s["lines"]],
                         [("Tithe", "50000.00", 2), ("Building", "15000.00", 1)])
        self.assertTrue(self.told(f"Your giving statement for {self.year} is ready"))
        self.manage("fund.set", {"id": self.building["id"], "on_statements": False})
        newer = self.manage("statement.issue", {"person": str(self.asha.id), "year": self.year})
        self.assertEqual(newer["total"], "50000.00")
        mine = self.member("statements.mine", {})["items"]
        self.assertEqual([x["id"] for x in mine], [newer["id"]])
        self.assertEqual(self.member("statement.mine", {"id": newer["id"]})["number"], f"GS-{self.year}-00002")
        boss, other = self.owner("Other pastor")
        with self.assertRaises(NotFound):
            self.call("giving.statement.void", {"id": newer["id"], "reason": "x"}, boss, other)
