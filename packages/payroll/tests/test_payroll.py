from datetime import date, timedelta
from decimal import Decimal

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.payroll.domain import entities as e
from siliconie.payroll.domain import rules

from support import PayrollTestCase


class Layers(LayerTests):
    package = "siliconie.payroll"


class Attacks(AttackTests):
    packages = ["payroll"]


def rule(**k):
    from uuid import uuid4
    return e.Deduction(id=uuid4(), container_id=uuid4(), name=k.pop("name", "x"), **k)


class Rules(SimpleTestCase):
    def test_paye_bands_are_progressive(self):
        table = rules.TANZANIA[1]["bands"]
        for basis, tax in (("270000", "0.00"), ("520000", "20000.00"), ("540000", "24000.00"),
                           ("760000", "68000.00"), ("1000000", "128000.00"), ("1500000", "278000.00")):
            self.assertEqual(rules.banded(Decimal(basis), table), Decimal(tax))

    def test_a_slip_takes_before_tax_first_and_keeps_the_employer_s_apart(self):
        rules_ = [rule(name=r["name"], kind=r["kind"], basis=r.get("basis", e.GROSS),
                       rate=Decimal(r["rate"]) if "rate" in r else None, bands=r.get("bands", []),
                       before_tax=r.get("before_tax", False), employer=r.get("employer", False), position=i)
                  for i, r in enumerate(rules.TANZANIA)]
        got = rules.slip([{"name": "Base pay", "amount": "600000"}], rules_)
        self.assertEqual((got["gross"], got["taxable"], got["deductions"], got["employer"], got["net"]),
                         (Decimal("600000.00"), Decimal("540000.00"), Decimal("84000.00"), Decimal("84000.00"),
                          Decimal("516000.00")))

    def test_bands_must_rise(self):
        with self.assertRaises(Exception):
            rules.bands([{"over": "100", "rate": "5"}, {"over": "50", "rate": "10"}])


class Runs(PayrollTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.rehema, self.juma, self.neema = (self.person(n) for n in ("Rehema", "Juma", "Neema"))
        job = self.call("positions.job.create", {"title": "Teller"}, self.boss, self.shop)
        desk = self.call("positions.position.create", {"job": job["id"], "headcount": 2}, self.boss, self.shop)
        for who in (self.juma, self.neema):
            self.call("employment.hire", {"person": str(who.id), "position": desk["id"]}, self.boss, self.shop)
        self.join(self.rehema, self.shop)
        self.grant(self.rehema, "owner", self.shop)
        self.pay(self.juma, "600000")
        self.pay(self.neema, "250000")
        self.act("deduction.template", {})
        today = date.today()
        self.start, self.end = today.replace(day=1), today.replace(day=1) + timedelta(days=27)

    def act(self, operation, data, by=None):
        return self.call(f"payroll.{operation}", data, by or self.boss, self.shop)

    def pay(self, who, amount):
        x = self.call("compensation.change.propose", {"person": str(who.id), "kind": "base", "amount": amount,
                                                      "currency": "TZS", "name": "Base pay",
                                                      "start_on": str(date.today().replace(day=1))},
                      self.boss, self.shop)
        self.call("compensation.change.decide", {"id": x["id"], "approve": True}, self.rehema, self.shop)

    def new_run(self):
        return self.act("run.create", {"start_on": str(self.start), "end_on": str(self.end), "currency": "TZS"})

    def test_a_run_works_out_everyone_s_payslip_and_another_person_approves_it(self):
        made = self.new_run()
        slips = {s["person"]: s for s in made["payslips"]}
        juma = slips[str(self.juma.id)]
        self.assertEqual((juma["gross"], juma["taxable"], juma["net"], juma["employer"]),
                         ("600000.00", "540000.00", "516000.00", "84000.00"))
        self.assertEqual(slips[str(self.neema.id)]["net"], "225000.00")  # below the PAYE threshold after NSSF
        self.assertEqual(made["net"], "741000.00")
        with self.assertRaises(NotFound):
            self.call("payroll.mine.show", {"id": juma["id"]}, self.juma, self.shop, audience="member")
        with self.assertRaises(Conflict) as own:
            self.act("run.approve", {"id": made["id"]})
        self.assertEqual(own.exception.code, "prepared_it_yourself")
        self.act("run.approve", {"id": made["id"]}, self.rehema)
        mine = self.call("payroll.mine.list", {}, self.juma, self.shop, audience="member")["items"]
        self.assertEqual([s["net"] for s in mine], ["516000.00"])
        told = Notification.objects.get(recipient_id=self.juma.id, type="payroll.payslip")
        self.assertNotIn("516", told.title + told.body)
        with self.assertRaises(Invalid):
            self.act("run.pay", {"id": made["id"], "reference": " "}, self.rehema)
        paid = self.act("run.pay", {"id": made["id"], "reference": "CRDB-7781"}, self.rehema)
        self.assertEqual(paid["status"], "paid")
        with self.assertRaises(Conflict):
            self.act("run.recalculate", {"id": made["id"]})

    def test_a_draft_is_worked_out_again_after_pay_changes(self):
        made = self.new_run()
        self.act("deduction.update", {"id": next(d["id"] for d in self.act("deduction.list", {})["items"]
                                                  if d["name"] == "PAYE"), "active": False})
        again = self.act("run.recalculate", {"id": made["id"]})
        juma = next(s for s in again["payslips"] if s["person"] == str(self.juma.id))
        self.assertEqual(juma["net"], "540000.00")

    def test_nobody_approves_their_own_pay(self):
        self.call("employment.hire", {"person": str(self.rehema.id), "position": self.call(
            "positions.position.create", {"job": self.call("positions.job.create", {"title": "Lead"}, self.boss,
                                                           self.shop)["id"]}, self.boss, self.shop)["id"]},
                  self.boss, self.shop)
        made = self.new_run()
        with self.assertRaises(Conflict) as own:
            self.act("run.approve", {"id": made["id"]}, self.rehema)
        self.assertEqual(own.exception.code, "own_pay_in_run")

    def test_pay_in_another_currency_is_left_out_and_said(self):
        made = self.act("run.create", {"start_on": str(self.start), "end_on": str(self.end), "currency": "USD"})
        juma = next(s for s in made["payslips"] if s["person"] == str(self.juma.id))
        self.assertEqual((juma["gross"], juma["left_out"]), ("0.00", ["Base pay (TZS)"]))

    def test_a_period_is_at_most_31_days_and_staff_only(self):
        with self.assertRaises(Invalid):
            self.act("run.create", {"start_on": str(self.start), "end_on": str(self.start + timedelta(days=40)),
                                    "currency": "TZS"})
        with self.assertRaises(Invalid):
            self.act("run.create", {"start_on": str(self.start), "end_on": str(self.end), "currency": "TZS",
                                    "people": [str(self.rehema.id)]})

    def test_staff_who_are_not_owners_cannot_run_payroll(self):
        with self.assertRaises(Forbidden):
            self.call("payroll.run.list", {}, self.juma, self.shop)
