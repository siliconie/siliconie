from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.rentals.domain import rules
from siliconie.rentals.infrastructure import models as m

from support import RentalsTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


class Layers(LayerTests):
    package = "siliconie.rentals"


class Attacks(AttackTests):
    packages = ["rentals"]


class Rentals(RentalsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.estate = self.owner("Boss")
        self.asha = self.person("Asha")
        self.flats = self.manage("property.set", {"name": "Mbezi Flats", "kind": "apartments"})
        self.a1 = self.manage("unit.set", {"property": self.flats["id"], "name": "A1", "rent": "300000",
                                           "deposit": "600000", "bedrooms": 2})
        self.a2 = self.manage("unit.set", {"property": self.flats["id"], "name": "A2", "rent": "250000"})
        self.today = timezone.now().astimezone(DAR).date()
        self.month = rules.period_of(self.today)

    def manage(self, op, data):
        return self.call(f"rentals.{op}", data, self.boss, self.estate)

    def let(self, unit=None, **extra):
        return self.manage("lease.start", {"unit": (unit or self.a1)["id"], "starts_on": self.today.isoformat(),
                                           "tenant": str(self.asha.id), **extra})

    def record(self, charge, amount):
        return self.call("billing.payment.record", {"invoice": charge["invoice"], "method": "cash",
                                                    "amount": amount}, self.boss, self.estate)

    def charges(self, lease):
        return {c["kind"]: c for c in self.manage("lease.show", {"id": lease["id"]})["charges"]}

    def test_letting_billing_rent_and_paying_it(self):
        x = self.let()
        self.assertEqual((x["rent"], x["deposit"], x["due_day"]), ("300000.00", "600000.00", min(self.today.day, 28)))
        self.assertEqual([(c["kind"], c["amount"], c["period"]) for c in x["charges"]],
                         [("deposit", "600000.00", ""), ("rent", "300000.00", self.month)])
        self.assertTrue(Notification.objects.filter(
            recipient_id=self.asha.id, title=f"Your lease of Mbezi Flats A1 starts on {self.today}").exists())
        self.assertEqual(self.manage("unit.list", {"status": "occupied"})["items"][0]["id"], self.a1["id"])
        with self.assertRaises(Conflict) as err:
            self.let()
        self.assertEqual(err.exception.code, "unit_not_vacant")
        self.assertEqual(self.manage("overview", {})["owed"], "300000.00")
        self.record(self.charges(x)["rent"], "100000")
        self.assertEqual(self.manage("lease.show", {"id": x["id"]})["owed"], "200000.00")
        self.record(self.charges(x)["rent"], "200000")
        self.assertEqual(self.charges(x)["rent"]["status"], "paid")
        self.assertEqual(self.manage("overview", {})["owing"], [])
        mine = self.call("rentals.mine", {}, self.asha, self.estate, audience="member")["items"]
        self.assertEqual([c["invoice_token"] != "" for c in mine[0]["charges"]], [True, True])

    def test_each_month_is_billed_once_ahead_of_time(self):
        x = self.let()
        nxt = rules.next_period(self.month)
        jobs = Job.objects.filter(operation="rentals.rent.bill")
        self.assertEqual(jobs.count(), 1)
        jobs.update(run_at=timezone.now())
        self.settle()
        rent = [c for c in self.manage("lease.show", {"id": x["id"]})["charges"] if c["kind"] == "rent"]
        self.assertEqual([c["period"] for c in rent], [self.month, nxt])
        self.assertTrue(Job.objects.filter(operation="rentals.rent.bill", status="queued",
                                           key__endswith=rules.next_period(nxt)).exists())
        self.assertEqual(self.manage("rent.bill_month", {"period": nxt})["billed"], 0)
        juma = self.let(self.a2, tenant=None, tenant_name="Juma", tenant_phone="0712000000")
        self.assertEqual(juma["tenant_name"], "Juma")
        with self.assertRaises(Invalid):
            self.manage("rent.bill_month", {"period": "2026-13"})

    def test_extra_charges_and_calling_them_off(self):
        x = self.let()
        water = self.manage("charge.add", {"lease": x["id"], "kind": "utility", "amount": "20000",
                                           "description": "Water, November"})
        self.assertEqual(water["status"], "billed")
        self.assertEqual(self.manage("lease.show", {"id": x["id"]})["owed"], "320000.00")
        self.assertEqual(self.manage("charge.void", {"id": water["id"], "reason": "Meter misread"})["status"], "void")
        rent = self.charges(x)["rent"]
        self.record(rent, "1000")
        with self.assertRaises(Conflict) as err:
            self.manage("charge.void", {"id": rent["id"], "reason": "No"})
        self.assertEqual(err.exception.code, "charge_has_payments")
        with self.assertRaises(Conflict):
            self.manage("property.set", {"id": self.flats["id"], "status": "archived"})
        with self.assertRaises(Conflict):
            self.manage("unit.set", {"id": self.a1["id"], "status": "maintenance"})

    def test_ending_a_lease_gives_the_deposit_back(self):
        x = self.let(ends_on=(self.today + timedelta(days=365)).isoformat())
        self.record(self.charges(x)["deposit"], "600000")
        with self.assertRaises(Invalid):
            self.manage("lease.end", {"id": x["id"], "keep": "700000"})
        done = self.manage("lease.end", {"id": x["id"], "keep": "100000", "note": "Broken window"})
        self.assertEqual((done["status"], done["deposit_kept"], done["deposit_returned"]),
                         ("ended", "100000.00", "500000.00"))
        self.assertIn("Give back 500000.00 of the deposit by hand.", done["end_note"])
        self.assertEqual(m.Unit.objects.get(id=self.a1["id"]).status, "vacant")
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id,
                                                    title__startswith="Your lease of Mbezi Flats A1 ended").exists())
        with self.assertRaises(Conflict) as err:
            self.manage("lease.end", {"id": x["id"]})
        self.assertEqual(err.exception.code, "lease_ended")
        self.assertEqual(self.let()["status"], "active")  # the unit can be let again

    def test_tenants_and_other_places(self):
        with self.assertRaises(Invalid):
            self.manage("lease.start", {"unit": self.a1["id"], "starts_on": self.today.isoformat()})
        x = self.let()
        stranger = self.person("Stranger")
        self.assertEqual(self.call("rentals.mine", {}, stranger, self.estate, audience="member")["items"], [])
        boss, other = self.owner("Other boss")
        with self.assertRaises(NotFound):
            self.call("rentals.lease.show", {"id": x["id"]}, boss, other)
