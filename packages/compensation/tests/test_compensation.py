from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.compensation.application import personal
from siliconie.compensation.domain import rules
from siliconie.compensation.domain.errors import Rejected
from siliconie.compensation.interface import api as compensation

from support import CompensationTestCase


def utc_today():
    return datetime.now(timezone.utc).date()


class Layers(LayerTests):
    package = "siliconie.compensation"


class Attacks(AttackTests):
    packages = ["compensation"]


class Rules(SimpleTestCase):
    def test_a_month(self):
        self.assertEqual(rules.monthly(Decimal("100"), "weekly"), Decimal("433.33"))
        self.assertEqual(rules.monthly(Decimal("1200000"), "yearly"), Decimal("100000.00"))
        self.assertEqual(rules.monthly(Decimal("5"), "once"), Decimal("0.00"))
        for bad in ("-1", "1.005", "abc"):
            with self.assertRaises(Rejected):
                rules.money(bad, "amount")


class Base(CompensationTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.rehema, self.asha, self.juma, self.neema = (self.person(n) for n in ("Rehema", "Asha", "Juma", "Neema"))
        lead = self.call("positions.job.create", {"title": "Head"}, self.boss, self.shop)
        job = self.call("positions.job.create", {"title": "Teller", "pay_min": "500000", "pay_max": "800000",
                                                 "currency": "TZS"}, self.boss, self.shop)
        head = self.call("positions.position.create", {"job": lead["id"]}, self.boss, self.shop)
        desk = self.call("positions.position.create", {"job": job["id"], "reports_to": head["id"], "headcount": 2},
                         self.boss, self.shop)
        for who, where in ((self.asha, head), (self.juma, desk), (self.neema, desk)):
            self.call("employment.hire", {"person": str(who.id), "position": where["id"]}, self.boss, self.shop)
        self.join(self.rehema, self.shop)
        self.grant(self.rehema, "owner", self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"compensation.{operation}", data, by or self.boss, self.shop)

    def me(self, operation, data, who):
        return self.call(f"compensation.{operation}", data, who, self.shop, audience="member")

    def base(self, amount, **more):
        return self.act("change.propose", {"person": str(self.juma.id), "kind": "base", "amount": amount,
                                           "currency": "TZS", **more})


class Pay(Base):
    def test_base_pay_and_a_raise(self):
        x = self.base("600000", reason="hire")
        self.assertEqual((x["status"], x["outside_range"]), ("proposed", False))
        with self.assertRaises(Conflict):
            self.base("650000")  # one waiting at a time
        with self.assertRaises(Conflict):
            self.act("change.decide", {"id": x["id"], "approve": True})  # Boss proposed it
        with self.assertRaises(Forbidden):
            self.call("compensation.change.decide", {"id": x["id"], "approve": True}, self.juma, self.shop)
        self.act("change.decide", {"id": x["id"], "approve": True}, self.rehema)
        self.assertTrue(Notification.objects.filter(type="compensation.update", recipient_id=self.juma.id).exists())
        shown = self.act("pay.show", {"person": str(self.juma.id)})
        self.assertEqual((shown["monthly"], shown["pay_range"]["job"]), ({"TZS": "600000.00"}, "Teller"))

        later = utc_today() + timedelta(days=30)
        raised = self.base("900000", start_on=str(later), reason="promotion")
        self.assertTrue(raised["outside_range"])
        self.act("change.decide", {"id": raised["id"], "approve": True}, self.rehema)
        self.assertEqual(self.act("pay.show", {"person": str(self.juma.id)})["monthly"], {"TZS": "600000.00"})
        self.assertEqual([str(x["amount"]) for x in compensation.pay_on(self.id_of(self.shop), self.juma.id, later)],
                         ["900000.00"])
        history = self.act("pay.show", {"person": str(self.juma.id)})["history"]
        self.assertEqual(history[0]["end_on"], str(later - timedelta(days=1)))
        self.assertEqual(self.act("pay.list", {})["monthly"], {"TZS": "600000.00"})

    def test_allowances_bonuses_and_ending(self):
        a = self.act("change.propose", {"person": str(self.juma.id), "kind": "allowance", "name": "Transport",
                                        "amount": "50000", "currency": "TZS"})
        line = self.act("change.decide", {"id": a["id"], "approve": True}, self.rehema)
        with self.assertRaises(Invalid):
            self.act("change.propose", {"person": str(self.juma.id), "kind": "allowance", "amount": "1",
                                        "currency": "TZS"})  # no name
        b = self.act("change.propose", {"person": str(self.juma.id), "kind": "bonus", "amount": "100000",
                                        "currency": "TZS"})
        with self.assertRaises(Invalid):
            self.act("change.decide", {"id": b["id"], "approve": False}, self.rehema)  # a reason to decline
        self.act("change.decide", {"id": b["id"], "approve": True}, self.rehema)
        today = utc_today()
        self.assertEqual(len(compensation.bonuses(self.id_of(self.shop), self.juma.id, today, today)), 1)
        shown = self.act("pay.show", {"person": str(self.juma.id)})
        self.assertEqual(shown["monthly"], {"TZS": "50000.00"})  # a bonus is not monthly
        allowance = next(x for x in shown["lines"] if x["kind"] == "allowance")
        end = self.act("change.propose", {"person": str(self.juma.id), "kind": "end", "line": allowance["id"],
                                          "end_on": str(today + timedelta(days=5))})
        self.act("change.decide", {"id": end["id"], "approve": True}, self.rehema)
        self.assertEqual(self.act("pay.show", {"person": str(self.juma.id)})["history"][0]["end_on"],
                         str(today + timedelta(days=5)))
        self.assertEqual(line["status"], "applied")

    def test_one_person_places_and_managers(self):
        self.call("kernel.settings.set", {"key": "compensation.two_person", "value": False}, self.boss, self.shop)
        x = self.base("700000")
        self.assertEqual(x["status"], "applied")
        self.join(self.boss, self.shop)
        mine = self.act("change.propose", {"person": str(self.boss.id), "kind": "bonus", "amount": "1",
                                           "currency": "TZS"})
        self.assertEqual(mine["status"], "proposed")  # never your own
        p = self.me("team.propose", {"person": str(self.juma.id), "kind": "bonus", "amount": "20000",
                                     "currency": "TZS", "note": "Great quarter"}, self.asha)
        self.assertEqual(p["status"], "proposed")
        with self.assertRaises(Invalid):
            self.me("team.propose", {"person": str(self.rehema.id), "kind": "bonus", "amount": "1",
                                     "currency": "TZS"}, self.asha)
        self.assertEqual(len(self.me("team.proposals", {}, self.asha)["items"]), 1)
        with self.assertRaises(NotFound):
            self.me("team.cancel", {"id": p["id"]}, self.neema)
        self.me("team.cancel", {"id": p["id"]}, self.asha)
        own = self.me("mine.show", {}, self.juma)
        self.assertEqual(own["monthly"], {"TZS": "700000.00"})
        with self.assertRaises(Forbidden):
            self.call("compensation.pay.show", {"person": str(self.juma.id)}, self.asha, self.shop)


class Benefits(Base):
    def test_plans_and_enrolment(self):
        health = self.act("plan.create", {"name": "Health cover", "type": "health", "cost": "40000",
                                          "currency": "TZS", "employer_share": "75", "dependants": 2,
                                          "self_enrol": True})
        pension = self.act("plan.create", {"name": "Pension", "type": "pension"})
        b = self.me("mine.enrol", {"plan": health["id"], "dependants": [{"name": "Zawadi", "relation": "child"}]},
                    self.juma)
        with self.assertRaises(Conflict):
            self.me("mine.enrol", {"plan": health["id"]}, self.juma)
        with self.assertRaises(Invalid):
            self.me("mine.dependants", {"id": b["id"], "dependants": [{"name": "A"}, {"name": "B"}, {"name": "C"}]},
                    self.juma)
        with self.assertRaises(Conflict):
            self.me("mine.enrol", {"plan": pension["id"]}, self.juma)
        self.act("benefit.enrol", {"plan": pension["id"], "person": str(self.juma.id)})
        self.assertEqual(len(self.me("mine.show", {}, self.juma)["benefits"]), 2)
        with self.assertRaises(NotFound):
            self.me("mine.end", {"id": b["id"]}, self.neema)
        self.act("plan.retire", {"id": health["id"]})
        with self.assertRaises(Conflict):
            self.act("benefit.enrol", {"plan": health["id"], "person": str(self.neema.id)})
        self.me("mine.end", {"id": b["id"]}, self.juma)
        self.assertEqual(self.act("plan.list", {})["items"][0]["members"] + 0, 0)

    def test_a_person_s_data(self):
        health = self.act("plan.create", {"name": "Health", "type": "health", "dependants": 1, "self_enrol": True})
        self.me("mine.enrol", {"plan": health["id"], "dependants": [{"name": "Zawadi"}]}, self.juma)
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.juma.id)["benefits"][0]["dependants"][0]["name"], "Zawadi")
            personal.erase(ctx, self.juma.id)
            self.assertEqual(personal.export(ctx, self.juma.id)["benefits"][0]["dependants"], [])
