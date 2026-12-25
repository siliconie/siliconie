from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import QuotesTestCase


class Layers(LayerTests):
    package = "siliconie.quotes"


class Attacks(AttackTests):
    packages = ["quotes"]


class Quoting(QuotesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.firm = self.owner("Bati")
        self.buyer = self.person("Asha")
        self.lines = [{"description": "Roofing sheets, 3m", "quantity": "40", "unit": "sheet", "unit_price": "28500"},
                      {"description": "Delivery to Mbezi", "quantity": "1", "unit_price": "60000"}]

    def mine(self, op, data=None):
        return self.call(f"quotes.{op}", data or {}, self.buyer, self.firm, audience="member")

    def firm_does(self, op, data):
        return self.call(f"quotes.{op}", data, self.boss, self.firm)

    def pay(self, invoice, amount):
        self.call("billing.payment.record", {"invoice": invoice, "method": "cash", "amount": amount},
                  self.boss, self.firm)

    def test_asked_quoted_accepted_and_paid(self):
        asked = self.mine("ask", {"title": "Roof for a 3-room house", "quantity": "40", "unit": "sheets",
                                  "contact_phone": "+255700000001"})
        self.assertEqual([x["title"] for x in self.firm_does("request.list", {"status": "open"})["items"]],
                         ["Roof for a 3-room house"])
        q = self.firm_does("quote.set", {"request": asked["id"], "lines": self.lines, "deposit_percent": 30,
                                         "terms": "Delivery within 5 days of the deposit."})
        self.assertEqual((q["number"][:2], q["total"], q["deposit"], q["status"]),
                         ("Q-", "1200000.00", "360000.00", "draft"))
        self.assertEqual(self.mine("mine")["items"], [])  # drafts aren't shown to the buyer
        sent = self.firm_does("quote.send", {"id": q["id"]})
        self.assertEqual(sent["valid_until"], str(timezone.localdate(timezone=ZoneInfo("Africa/Dar_es_Salaam")) + timedelta(days=14)))
        with self.assertRaises(Conflict):  # sent quotes don't change
            self.firm_does("quote.set", {"id": q["id"], "deposit_percent": 0})
        self.assertTrue(Notification.objects.filter(recipient_id=self.buyer.id,
                                                    type="quotes.quote.sent").exists())
        self.assertEqual(self.mine("requests")["items"][0]["status"], "quoted")

        got = self.mine("accept", {"id": q["id"]})
        self.assertEqual(got["status"], "accepted")
        self.assertTrue(got["deposit_token"] and got["balance_token"])
        self.assertTrue(Notification.objects.filter(recipient_id=self.boss.id,
                                                    type="quotes.quote.accepted").exists())
        self.pay(got["deposit_invoice"], "360000")
        self.assertTrue(self.firm_does("quote.show", {"id": q["id"]})["deposit_paid"])
        self.pay(got["balance_invoice"], "840000")
        self.assertEqual(self.firm_does("quote.show", {"id": q["id"]})["status"], "paid")
        self.assertEqual(self.mine("requests")["items"][0]["status"], "closed")

    def test_declined_run_out_withdrawn_and_cancelled(self):
        q = self.firm_does("quote.set", {"person": str(self.buyer.id), "title": "Cement", "lines": self.lines[:1]})
        self.firm_does("quote.send", {"id": q["id"]})
        self.assertEqual(self.mine("decline", {"id": q["id"], "reason": "Too dear"})["status"], "declined")
        with self.assertRaises(Conflict):
            self.mine("accept", {"id": q["id"]})

        late = self.firm_does("quote.set", {"person": str(self.buyer.id), "title": "Sand", "lines": self.lines[:1],
                                            "valid_until": str(timezone.localdate(timezone=ZoneInfo("Africa/Dar_es_Salaam")))})
        self.firm_does("quote.send", {"id": late["id"]})
        Job.objects.filter(operation="quotes.quote.expire").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(self.firm_does("quote.show", {"id": late["id"]})["status"], "expired")

        taken = self.firm_does("quote.set", {"person": str(self.buyer.id), "title": "Nails", "lines": self.lines,
                                             "deposit_percent": 50})
        self.firm_does("quote.send", {"id": taken["id"]})
        got = self.mine("accept", {"id": taken["id"]})
        self.pay(got["deposit_invoice"], "600000")
        off = self.firm_does("quote.withdraw", {"id": taken["id"], "reason": "Out of stock"})
        self.assertEqual(off["status"], "cancelled")
        self.assertIn("Give back 600000.00 TZS by hand", off["note"])

    def test_checks_and_other_places(self):
        with self.assertRaises(Invalid):
            self.firm_does("quote.set", {"person": str(self.buyer.id), "title": "X", "lines": []})
        with self.assertRaises(Invalid):
            self.mine("ask", {"title": "Late", "needed_by": "2001-01-01"})
        draft = self.firm_does("quote.set", {"person": str(self.buyer.id), "title": "Paint", "lines": self.lines})
        with self.assertRaises(NotFound):  # a draft isn't the buyer's to answer
            self.mine("accept", {"id": draft["id"]})
        boss, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("quotes.quote.send", {"id": draft["id"]}, boss, other)
        stranger = self.person("Juma")
        self.firm_does("quote.send", {"id": draft["id"]})
        with self.assertRaises(NotFound):
            self.call("quotes.accept", {"id": draft["id"]}, stranger, self.firm, audience="member")
