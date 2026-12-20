import json
import random
from contextlib import ExitStack
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock
from uuid import uuid4

from django.test import SimpleTestCase
from django.utils import timezone as clock

from siliconie.kernel import Conflict, Forbidden, Invalid, KernelError, NotFound, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.contracts.domain import entities as e
from siliconie.contracts.domain import rules
from siliconie.contracts.domain.errors import Refused, Rejected
from siliconie.contracts.infrastructure import models as m
from siliconie.notifications.models import Notification
from siliconie.payments.application import payments
from siliconie.payments.application.ports import Outcome
from siliconie.payments.infrastructure.models import Payment as Collected
from siliconie.payments.interface.providers import Provider, Started

from support import ContractsBase

D = Decimal
DAY = date(2026, 6, 1)


class Layers(LayerTests):
    package = "siliconie.contracts"


class Attacks(AttackTests):
    packages = ["contracts"]


class Money(SimpleTestCase):
    def contract(self, **extra):
        given = {"sum": D("1000000"), "status": e.ACTIVE, "starts_on": DAY, "ends_on": DAY + timedelta(days=100),
                 **extra}
        return e.Contract(id=uuid4(), container_id=uuid4(), title="T", bill_id=uuid4(), currency="TZS", **given)

    def cert(self, c, work, last=None, kind=e.INTERIM, on=DAY, **extra):
        made = e.Certificate(id=uuid4(), contract_id=c.id, container_id=c.container_id, number=1, kind=kind,
                             valued_on=on, **extra)
        return rules.statement(c, made, D(work), last)

    def test_a_whole_contract_worked_out_by_hand(self):
        c = self.contract(advance=D("200000"), advance_rate=D(20), recovery_rate=D(25))
        advance = self.cert(c, 0, kind=e.ADVANCE)
        self.assertEqual((advance.due, advance.vat, advance.payable), (D(200000), D(36000), D(236000)))
        one = self.cert(c, 400000, advance)
        # 400,000 - 10% retention (40,000) + 200,000 advance - 25% of the work (100,000) - 200,000 certified
        self.assertEqual((one.withheld, one.recovered, one.due), (D(40000), D(100000), D(260000)))
        two = self.cert(c, 900000, one)
        # retention stops at 5% of the sum; the advance is all back
        self.assertEqual((two.withheld, two.recovered, two.due), (D(50000), D(200000), D(850000) - D(460000)))
        c.completed_on = DAY + timedelta(days=90)
        three = self.cert(c, 1000000, two)
        self.assertEqual((three.held, three.due), (D(25000), D(1000000) - D(25000) - D(850000)))
        last = self.cert(c, 1000000, three, kind=e.FINAL)
        self.assertEqual((last.held, last.due, last.certified), (D(0), D(25000), D(1000000)))

    def test_retention_is_held_on_the_new_work_of_the_certificate_at_completion(self):
        c = self.contract()
        one = self.cert(c, 200000)
        c.completed_on = DAY
        two = self.cert(c, 400000, one)
        self.assertEqual((two.withheld, two.released, two.held), (D(40000), D(20000), D(20000)))

    def test_less_work_than_before_is_carried_and_never_below_zero(self):
        c = self.contract(retention_rate=D(0))
        one = self.cert(c, 300000)
        two = self.cert(c, 250000, one)
        self.assertEqual((two.due, two.vat, two.carried, two.certified), (D(0), D(0), D(-50000), D(300000)))
        self.assertEqual(self.cert(c, 400000, two).due, D(100000))

    def test_damages_grow_with_lateness_up_to_their_limit(self):
        c = self.contract(damages_per_day=D(5000), ends_on=DAY)
        for days, most in ((0, 0), (3, 15000), (20, 100000), (50, 100000)):
            self.assertEqual(rules.most_damages(c, DAY + timedelta(days=days)), D(most))
        c.completed_on = DAY + timedelta(days=2)  # lateness stops there
        self.assertEqual(rules.most_damages(c, DAY + timedelta(days=50)), D(10000))
        c.ends_on = DAY + timedelta(days=1)  # more time was agreed: what was taken is given back
        taken = self.cert(c, 100000, on=DAY + timedelta(days=50), damages=D(10000))
        self.assertEqual(taken.damages, D(5000))

    def test_at_the_end_the_contractor_got_the_work_less_what_was_taken_off(self):
        """Whatever happened on the way."""
        dice = random.Random(7)
        for _ in range(300):
            c = self.contract(sum=D(dice.randrange(10**5, 10**9)) / 100, retention_rate=D(dice.randrange(0, 20)),
                              retention_limit=D(dice.randrange(1, 10)), release_rate=D(dice.randrange(0, 101)),
                              damages_per_day=D(dice.randrange(0, 1000)), ends_on=DAY)
            rate = dice.randrange(0, 30)
            c.advance, c.recovery_rate = rules.share(c.sum, D(rate)), D(rate + dice.randrange(0, 30))
            last, done, off, work, damages = None, [], D(0), D(0), D(0)
            if c.advance:
                last = self.cert(c, 0, kind=e.ADVANCE)
                done.append(last)
            steps = dice.randrange(1, 8)
            for n in range(steps + 1):
                final = n == steps
                if n == steps - 1:
                    c.completed_on = DAY + timedelta(days=40)
                if not final:
                    work = max(D(0), work + D(dice.randrange(-10**4, 10**8)) / 100)
                taken = D(dice.randrange(0, 10**4)) / 100
                on = DAY + timedelta(days=n * 10)
                damages = rules.most_damages(c, on) if dice.random() < 0.5 else damages
                last = self.cert(c, work, last, kind=e.FINAL if final else e.INTERIM, on=on, damages=damages,
                                 deductions=[{"title": "x", "amount": str(taken)}])
                off += taken
                done.append(last)
                self.assertTrue(0 <= last.held <= rules.share(c.sum, c.retention_limit))
                self.assertGreaterEqual(last.due, 0)
            self.assertEqual((last.held, last.recovered), (D(0), last.advance))
            self.assertEqual(sum(s.due for s in done) + last.carried, work - last.damages - off)
            self.assertEqual(e.Statement.read(last.kept()), last)

    def test_terms_that_would_quietly_do_nothing_are_refused(self):
        for given, field in (({"retention_limit": D(0)}, "retention_limit"), ({"ends_on": None}, "ends_on"),
                             ({"ends_on": DAY - timedelta(days=1)}, "ends_on"),
                             ({"damages_per_day": D(1), "damages_limit": D(0)}, "damages_limit"),
                             ({"advance_rate": D(20), "recovery_rate": D(19)}, "recovery_rate")):
            with self.subTest(field), self.assertRaises(Rejected) as caught:
                rules.may_send(self.contract(**given))
            self.assertEqual(caught.exception.field, field)
        rules.may_send(self.contract())

    def test_when_each_kind_can_be_made(self):
        c = self.contract()
        for kind in (e.ADVANCE, e.FINAL):
            with self.assertRaises(Refused):
                rules.may_be(kind, c, None, DAY)
        c.status, c.defects_until = e.COMPLETED, DAY
        with self.assertRaises(Refused):
            rules.may_be(e.FINAL, c, None, DAY - timedelta(days=1))
        rules.may_be(e.FINAL, c, None, DAY)
        c.status = e.TERMINATED
        rules.may_be(e.FINAL, c, None, DAY)
        with self.assertRaises(Refused):
            rules.may_be(e.INTERIM, c, None, DAY)


class Steps(ContractsBase):
    """A buyer's office, a contractor's firm, and what they do."""

    def setUp(self):
        super().setUp()
        self.boss, self.office = self.owner("Boss")
        self.clerk = self.person("Clerk")
        self.join(self.clerk, self.office)
        self.grant(self.clerk, "manager", self.office)
        self.asha, self.firm = self.owner("Asha")
        self.baraka, self.other = self.owner("Baraka")
        self.chiku = self.person("Chiku")
        for what in ("contract", "change", "certificate"):
            self.staff("approvals.flow.set", {"subject_type": f"contracts.{what}", "steps": []})
        self.today = clock.localdate()

    # -- doing things -----------------------------------------------------------------------------------------------
    def staff(self, operation, data=None, by=None):
        return self.call(operation, data, by or self.boss, self.office)

    def work(self, operation, data=None, who=None):
        """As Asha for her firm, or as Chiku for themself."""
        if who is self.chiku:
            return self.call(f"contracts.mine.{operation}", data, who, audience="member")
        return self.call(f"contracts.work.{operation}", data, who or self.asha,
                         self.other if who is self.baraka else self.firm)

    def bill(self):
        made = self.staff("boq.bill.create", {"title": "Classroom block"})["id"]
        self.staff("boq.bill.load", {"id": made, "rows": [
            {"kind": "item", "title": "Concrete", "unit": "m3", "quantity": "10", "rate": "10000"},
            {"kind": "item", "title": "Doors", "unit": "no", "quantity": "2", "rate": "50000"}]})
        return made  # 200,000

    def draft(self, who=None, **terms):
        to = {"person": str(self.chiku.id)} if who is self.chiku else {"place": self.firm["id"]}
        made = self.staff("contracts.contract.create", {"bill": self.bill(), **to})["id"]
        given = {"starts_on": self.day(-30), "ends_on": self.day(30), **terms}
        self.staff("contracts.contract.update", {"id": made, **given})
        return made

    def sent(self, who=None, **terms):
        made = self.draft(who, **terms)
        self.assertEqual(self.staff("contracts.contract.send", {"id": made})["status"], "sent")
        return made

    def signed(self, who=None, **terms):
        made = self.sent(who, **terms)
        self.work("answer", {"id": made, "accept": True}, who)
        return made

    def show(self, c):
        return self.staff("contracts.contract.show", {"id": c})

    def lines(self, c):
        return {x["title"]: x["id"] for x in self.show(c)["bill"]["lines"]}

    def done(self, c, **quantities):
        ids = self.lines(c)
        return {ids[k.capitalize()]: v for k, v in quantities.items()}

    def claimed(self, c, who=None, **quantities):
        made = self.work("claim", {"id": c}, who)["id"]
        self.work("save_claim", {"id": c, "certificate": made, "quantities": self.done(c, **quantities)}, who)
        self.work("submit_claim", {"id": c, "certificate": made}, who)
        return made

    def cert(self, operation, c, x, by=None, **data):
        return self.staff(f"contracts.certificate.{operation}", {"id": c, "certificate": x, **data}, by)

    def certified(self, c, who=None, **quantities):
        made = self.claimed(c, who, **quantities)
        out = self.cert("certify", c, made)
        self.assertEqual(out["status"], "certified")
        return out

    def complete(self, c, days=0):
        return self.staff("contracts.contract.complete", {"id": c, "on": self.day(-days)})

    def pay(self, c, x, amount, **extra):
        return self.staff("contracts.payment.record", {"id": c, "certificate": x, "amount": amount,
                                                       "paid_on": self.day(0), **extra})

    # -- expecting things -------------------------------------------------------------------------------------------
    def refused(self, code, act, *args, error=Conflict, **kwargs):
        with self.assertRaises(error) as caught:
            act(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, act, *args, **kwargs):
        with self.assertRaises(Invalid) as caught:
            act(*args, **kwargs)
        self.assertEqual(caught.exception.fields, fields)

    def told(self, person, kind):
        return Notification.objects.filter(recipient_id=person.id, type=f"contracts.{kind}").count()

    def day(self, days):
        return (clock.now().astimezone(rules_zone()).date() + timedelta(days=days)).isoformat()


class Contracts(Steps):
    # -- the whole way ----------------------------------------------------------------------------------------------
    def test_from_a_bill_to_a_closed_contract(self):
        c = self.signed(advance_rate="20", recovery_rate="25", defects_days=0)
        self.assertEqual((self.show(c)["sum"], self.show(c)["advance"]), ("200000.00", "40000.00"))
        advance = self.staff("contracts.certificate.start", {"id": c, "kind": "advance"})["id"]
        self.assertEqual(self.cert("certify", c, advance)["payable"], "47200.00")
        one = self.certified(c, concrete="5")  # 50,000 - 5,000 - 12,500 recovered
        self.assertEqual((one["number"], one["statement"]["due"], one["payable"]), (2, "32500.00", "38350.00"))
        self.certified(c, concrete="10", doors="2")
        so_far = self.show(c)["so_far"]
        self.assertEqual((so_far["retention_held"], so_far["advance_left"], so_far["certified"]),
                         ("10000.00", "0.00", "190000.00"))
        self.complete(c)
        half = self.certified(c, doors="2")
        self.assertEqual((half["statement"]["due"], half["statement"]["held"]), ("5000.00", "5000.00"))
        final = self.staff("contracts.certificate.start", {"id": c, "kind": "final"})["id"]
        self.assertEqual(self.cert("certify", c, final)["statement"]["due"], "5000.00")
        shown = self.show(c)
        self.assertEqual((shown["status"], shown["so_far"]["certified"], shown["so_far"]["payable"]),
                         ("closed", "200000.00", "236000.00"))
        self.assertEqual([(r["withheld"], r["released"], r["held"]) for r in shown["retention"]], [
            ("5000.00", "0.00", "5000.00"), ("5000.00", "0.00", "10000.00"), ("0.00", "5000.00", "5000.00"),
            ("0.00", "5000.00", "0.00")])
        self.assertEqual(self.told(self.asha, "certified"), 5)
        self.pay(c, final, "5900")  # what is owed is still paid after it closed

    def test_an_accepted_award_becomes_a_contract_once(self):
        self.staff("approvals.flow.set", {"subject_type": "tender.award", "steps": []})
        t = self.staff("tender.tender.create", {"title": "Classroom block"})
        self.staff("boq.bill.load", {"id": t["bill"], "rows": [
            {"kind": "item", "title": "Concrete", "unit": "m3", "quantity": "10", "rate": "777"}]})
        self.staff("tender.tender.update", {"id": t["id"], "closes_at": (clock.now() + timedelta(days=9)).isoformat()})
        self.staff("tender.tender.publish", {"id": t["id"]})
        bid = self.call("tender.bid.start", {"id": t["id"]}, self.asha, self.firm)
        line = self.call("tender.bid.tender", {"id": t["id"]}, self.asha, self.firm)["bill"]["lines"][0]["id"]
        self.call("tender.bid.save", {"id": bid["id"], "lines": [{"line": line, "rate": "900"}]}, self.asha, self.firm)
        self.call("tender.bid.submit", {"id": bid["id"]}, self.asha, self.firm)
        from siliconie.tender.infrastructure.models import Tender
        Tender.objects.filter(id=t["id"]).update(closes_at=clock.now())
        self.staff("tender.offer.open", {"id": t["id"]})
        self.staff("tender.offer.evaluate", {"id": t["id"]})
        self.staff("tender.award.propose", {"id": t["id"], "bid": bid["id"]})
        self.call("tender.bid.answer", {"id": bid["id"], "accept": True}, self.asha, self.firm)
        found = self.staff("contracts.contract.list", {})["items"]
        self.assertEqual([(x["title"], x["sum"], x["contractor"]["name"]) for x in found],
                         [("Classroom block", "9000.00", "Asha Co")])
        c = found[0]["id"]
        self.assertEqual((self.show(c)["bill"]["total"], self.told(self.boss, "drafted")), ("9000.00", 1))
        self.refused("contract_cancel_instead", self.staff, "contracts.contract.remove", {"id": c})
        self.staff("approvals.flow.clear", {"subject_type": "contracts.contract"})
        self.staff("contracts.contract.update", {"id": c, "starts_on": self.day(0), "ends_on": self.day(9)})
        self.assertEqual(self.staff("contracts.contract.send", {"id": c})["status"], "sent")  # the award was approved
        self.work("answer", {"id": c, "accept": True})
        self.assertEqual(self.certified(c, concrete="10")["statement"]["work"], "9000.00")  # not at the 777
        row = m.Contract.objects.get(id=c)
        from siliconie.contracts.application import agreements
        with system_context(row.container_id) as there:  # the event comes again
            agreements.from_award(there, mock.Mock(bill=row.bill_id, place=row.place_id, person=None,
                                                   offer=row.offer_id, container=row.container_id, currency="TZS",
                                                   award=row.source_id,
                                                   version=row.version_id, amount=row.sum))
        self.assertEqual(m.Contract.objects.count(), 1)

    # -- agreeing ---------------------------------------------------------------------------------------------------
    def test_terms_are_fixed_once_the_contractor_accepts(self):
        c = self.draft()
        self.refused("no_such_contract", self.work, "show", {"id": c}, error=NotFound)  # still a draft
        self.staff("contracts.contract.send", {"id": c})
        self.assertEqual(self.told(self.asha, "sent"), 1)
        self.refused("contract_is_sent", self.staff, "contracts.contract.update", {"id": c, "vat_rate": "0"})
        self.wrong({"reason": "required"}, self.work, "answer", {"id": c, "accept": False})
        self.work("answer", {"id": c, "accept": False, "reason": "Too short"})
        self.assertEqual((self.show(c)["status"], self.show(c)["reason"]), ("draft", "Too short"))
        self.refused("no_such_contract", self.work, "show", {"id": c}, error=NotFound)
        self.staff("contracts.contract.update", {"id": c, "ends_on": self.day(60)})
        self.staff("contracts.contract.send", {"id": c})
        self.work("answer", {"id": c, "accept": True})
        self.refused("contract_is_active", self.staff, "contracts.contract.update", {"id": c, "vat_rate": "0"})
        self.refused("contract_is_active", self.staff, "contracts.contract.cancel", {"id": c, "reason": "x"})
        self.refused("contract_is_active", self.work, "answer", {"id": c, "accept": False, "reason": "x"})

    def test_one_without_an_award_needs_approval(self):
        self.staff("approvals.flow.clear", {"subject_type": "contracts.contract"})
        c = self.draft()
        out = self.staff("contracts.contract.send", {"id": c})
        self.assertEqual(out["status"], "approving")
        self.refused("no_such_contract", self.work, "show", {"id": c}, error=NotFound)
        with self.assertRaises(KernelError):
            self.staff("approvals.request.decide", {"id": out["approval"]["id"], "answer": "approve"})
        self.staff("approvals.request.withdraw", {"id": out["approval"]["id"]})
        self.assertEqual(self.show(c)["status"], "draft")
        again = self.staff("contracts.contract.send", {"id": c})["approval"]["id"]
        self.staff("approvals.request.decide", {"id": again, "answer": "approve"}, self.clerk)
        self.assertEqual(self.show(c)["status"], "sent")

    def test_the_contractor_is_somebody_else_and_every_line_has_a_rate(self):
        bill = self.bill()
        self.refused("contract_with_itself", self.staff, "contracts.contract.create",
                     {"bill": bill, "place": self.office["id"]})
        self.refused("contract_with_itself", self.staff, "contracts.contract.create",
                     {"bill": bill, "person": str(self.clerk.id)})
        self.wrong({"place": "contract_place_or_person"}, self.staff, "contracts.contract.create", {"bill": bill})
        self.staff("boq.bill.load", {"id": bill, "rows": [{"kind": "item", "title": "X", "unit": "no",
                                                           "quantity": "1"}]})
        c = self.staff("contracts.contract.create", {"bill": bill, "place": self.firm["id"]})["id"]
        self.wrong({"starts_on": "required"}, self.staff, "contracts.contract.send", {"id": c})
        self.staff("contracts.contract.update", {"id": c, "starts_on": self.day(0), "ends_on": self.day(1)})
        self.refused("contract_lines_unpriced", self.staff, "contracts.contract.send", {"id": c})
        self.staff("contracts.contract.remove", {"id": c})

    def test_the_bill_may_change_in_boq_without_touching_the_contract(self):
        c = self.signed()
        self.staff("boq.line.update", {"bill": self.show(c)["bill_id"], "id": self.lines(c)["Concrete"],
                                       "rate": "1", "quantity": "1"})
        self.assertEqual(self.show(c)["bill"]["total"], "200000.00")
        self.assertEqual(self.certified(c, concrete="10")["statement"]["work"], "100000.00")

    # -- claims and certificates ------------------------------------------------------------------------------------
    def test_a_claim_is_valued_and_the_contractor_sees_the_result_when_it_is_certified(self):
        c = self.signed()
        x = self.work("claim", {"id": c})["id"]
        seen = self.work("save_claim", {"id": c, "certificate": x, "quantities": self.done(c, concrete="8")})
        self.assertEqual(seen["statement"]["due"], "72000.00")  # what it would come to
        self.assertIsNone(self.cert("show", c, x)["statement"])  # not handed in yet
        self.refused("certificate_is_draft", self.cert, "value", c, x, remarks="Hm")
        self.work("submit_claim", {"id": c, "certificate": x})
        self.assertEqual(self.told(self.boss, "claimed"), 1)
        self.refused("certificate_is_submitted", self.work, "save_claim", {"id": c, "certificate": x, "note": "y"})
        self.cert("value", c, x, self.clerk, quantities=self.done(c, concrete="6"), remarks="Two not cured",
                  deductions=[{"title": "Water used", "amount": "1000"}])
        waiting = self.work("certificate", {"id": c, "certificate": x})
        self.assertEqual((waiting["status"], waiting["claimed"], waiting["statement"]),
                         ("submitted", "80000.00", None))
        self.assertNotIn("Two not cured", json.dumps(self.work("show", {"id": c})))
        self.cert("certify", c, x)
        seen = self.work("certificate", {"id": c, "certificate": x})
        self.assertEqual((seen["statement"]["work"], seen["statement"]["due"], seen["remarks"]),
                         ("60000.00", "53000.00", "Two not cured"))

    def test_a_claim_is_sent_back_as_it_was_made(self):
        c = self.signed()
        x = self.claimed(c, concrete="8")
        self.cert("value", c, x, quantities=self.done(c, concrete="2", doors="1"))
        self.refused("certificate_claimed", self.cert, "remove", c, x)
        self.cert("send_back", c, x, reason="Show the doors")
        seen = self.work("certificate", {"id": c, "certificate": x})
        self.assertEqual((seen["status"], seen["reason"], seen["work"]["value"]),
                         ("draft", "Show the doors", "80000.00"))
        self.work("submit_claim", {"id": c, "certificate": x})

    def test_one_at_a_time_and_staff_need_not_wait_for_a_claim(self):
        c = self.signed()
        self.work("claim", {"id": c})
        self.refused("certificate_open", self.work, "claim", {"id": c})
        mine = self.staff("contracts.certificate.start", {"id": c})["id"]  # the unfinished claim gives way
        self.refused("certificate_open", self.work, "claim", {"id": c})
        self.refused("no_such_certificate", self.work, "certificate", {"id": c, "certificate": mine}, error=NotFound)
        self.refused("certificate_not_claimed", self.cert, "send_back", c, mine, reason="x")
        self.cert("remove", c, mine)
        self.assertEqual(self.show(c)["certificates"], [])

    def test_no_more_is_certified_than_the_bill_has_unless_it_is_remeasured(self):
        c = self.signed()
        x = self.work("claim", {"id": c})["id"]
        self.work("save_claim", {"id": c, "certificate": x, "quantities": self.done(c, concrete="11")})
        self.refused("certificate_over_measured", self.work, "submit_claim", {"id": c, "certificate": x})
        x = self.staff("contracts.certificate.start", {"id": c})["id"]
        self.cert("value", c, x, quantities=self.done(c, concrete="11"))
        self.refused("certificate_over_measured", self.cert, "certify", c, x)
        free = self.signed(remeasured=True)
        self.assertEqual(self.certified(free, concrete="11")["statement"]["work"], "110000.00")

    def test_nothing_certified_changes_and_a_mistake_is_put_right_by_the_next(self):
        c = self.signed()
        x = self.certified(c, concrete="10")
        for operation, data in (("value", {"remarks": "x"}), ("certify", {}), ("take_back", {}), ("remove", {}),
                                ("send_back", {"reason": "x"})):
            self.refused("certificate_is_certified", self.cert, operation, c, x["id"], **data)
        less = self.certified(c, concrete="5")["statement"]
        self.assertEqual((less["due"], less["carried"], less["payable"]), ("0.00", "-45000.00", "0.00"))
        self.assertEqual(self.certified(c, concrete="10", doors="1")["statement"]["due"], "50000.00")

    def test_only_what_was_taken_off_is_given_back(self):
        c = self.signed()
        x = self.claimed(c, concrete="5")
        give = [{"title": "Bonus", "amount": "-1"}]
        self.wrong({"deductions": "contract_gives_back_too_much"}, self.cert, "value", c, x, deductions=give)
        self.cert("value", c, x, deductions=[{"title": "Defects", "amount": "3000"}])
        self.assertEqual(self.cert("certify", c, x)["statement"]["due"], "42000.00")
        x = self.staff("contracts.certificate.start", {"id": c})["id"]
        self.wrong({"deductions": "contract_gives_back_too_much"}, self.cert, "value", c, x,
                   deductions=[{"title": "Mended", "amount": "-3000.01"}])
        back = self.cert("value", c, x, deductions=[{"title": "Mended", "amount": "-3000"}])
        self.assertEqual(back["statement"]["due"], "3000.00")

    def test_damages_only_for_lateness(self):
        c = self.signed(ends_on=self.day(-4), damages_per_day="1000")
        x = self.claimed(c, concrete="10")
        shown = self.cert("show", c, x)
        self.assertEqual((shown["late_days"], shown["most_damages"]), (4, "4000.00"))
        self.wrong({"damages": "contract_damages_too_high"}, self.cert, "value", c, x, damages="4001")
        self.assertEqual(self.cert("value", c, x, damages="4000")["statement"]["due"], "86000.00")
        self.wrong({"valued_on": "contract_day_wrong"}, self.cert, "value", c, x, valued_on=self.day(1))

    # -- approval ---------------------------------------------------------------------------------------------------
    def waiting(self):
        self.staff("approvals.flow.clear", {"subject_type": "contracts.certificate"})
        c = self.signed()
        x = self.claimed(c, concrete="5")
        out = self.cert("certify", c, x)
        self.assertEqual((out["status"], out["payable"]), ("approving", None))
        return c, x, out["approval"]["id"]

    def test_a_certificate_waits_for_somebody_else(self):
        c, x, request = self.waiting()
        self.assertEqual(self.work("certificate", {"id": c, "certificate": x})["status"], "submitted")
        with self.assertRaises(KernelError):
            self.staff("approvals.request.decide", {"id": request, "answer": "approve"})
        self.refused("contract_certificate_waiting", self.complete, c)  # it would change what is being approved
        self.refused("certificate_is_approving", self.cert, "value", c, x, remarks="x")
        self.staff("approvals.request.decide", {"id": request, "answer": "approve"}, self.clerk)
        self.assertEqual(self.cert("show", c, x)["payable"], "53100.00")

    def test_whoever_valued_it_cannot_approve_it(self):
        self.staff("approvals.flow.clear", {"subject_type": "contracts.certificate"})
        c = self.signed()
        x = self.claimed(c, concrete="5")
        self.cert("value", c, x, self.clerk, remarks="Fine")
        request = self.cert("certify", c, x)["approval"]["id"]
        with self.assertRaises(KernelError):
            self.staff("approvals.request.decide", {"id": request, "answer": "approve"}, self.clerk)

    def test_a_refused_or_withdrawn_one_is_valued_again(self):
        c, x, request = self.waiting()
        self.staff("approvals.request.decide", {"id": request, "answer": "reject", "note": "No"}, self.clerk)
        self.assertEqual(self.cert("show", c, x)["status"], "submitted")
        again = self.cert("certify", c, x)["approval"]["id"]
        self.staff("approvals.request.withdraw", {"id": again})
        self.assertEqual(self.cert("show", c, x)["status"], "submitted")
        self.cert("certify", c, x)
        self.assertEqual(self.cert("take_back", c, x)["status"], "submitted")
        last = self.cert("certify", c, x)["approval"]["id"]
        self.staff("approvals.request.decide", {"id": last, "answer": "approve"}, self.clerk)
        self.assertEqual(self.cert("show", c, x)["status"], "certified")

    # -- changes ----------------------------------------------------------------------------------------------------
    def test_a_change_counts_once_both_agreed(self):
        c = self.signed()
        bill = self.show(c)["bill_id"]
        self.certified(c, concrete="5")
        self.staff("boq.line.update", {"bill": bill, "id": self.lines(c)["Concrete"], "quantity": "20", "rate": "1"})
        self.staff("boq.line.remove", {"bill": bill, "id": self.lines(c)["Doors"]})
        self.staff("boq.bill.load", {"id": bill, "rows": [
            {"kind": "item", "title": "Windows", "unit": "no", "quantity": "4", "rate": "20000"}]})
        out = self.staff("contracts.change.propose", {"id": c, "title": "Windows", "reason": "Light", "days": 10,
                                                      "new_bill": True})
        change = out["changes"][0]
        self.assertEqual((out["sum"], change["after"], change["status"]), ("200000.00", "280000.00", "offered"))
        self.assertNotIn("Windows", self.lines(c))
        self.assertEqual(self.told(self.asha, "change"), 1)
        open_claim = self.work("claim", {"id": c})["id"]
        self.work("save_claim", {"id": c, "certificate": open_claim, "quantities": self.done(c, concrete="7")})
        self.wrong({"reason": "required"}, self.work, "answer_change",
                   {"id": c, "change": change["id"], "agree": False})
        seen = self.work("answer_change", {"id": c, "change": change["id"], "agree": True})
        self.assertEqual((seen["sum"], seen["ends_on"]), ("280000.00", self.day(40)))
        claim = self.work("certificate", {"id": c, "certificate": open_claim})  # carried on, on the new bill
        self.assertEqual((claim["work"]["value"], [x["title"] for x in claim["work"]["lines"]]),
                         ("70000.00", ["Concrete", "Windows"]))
        self.work("save_claim", {"id": c, "certificate": open_claim, "quantities": self.done(c, windows="4")})
        self.work("submit_claim", {"id": c, "certificate": open_claim})
        self.assertEqual(self.cert("certify", c, open_claim)["statement"]["work"], "150000.00")

    def test_work_already_measured_cannot_be_changed_away(self):
        c = self.signed()
        self.certified(c, concrete="5")
        self.staff("boq.line.remove", {"bill": self.show(c)["bill_id"], "id": self.lines(c)["Concrete"]})
        self.refused("boq_measured_line_removed", self.staff, "contracts.change.propose",
                     {"id": c, "title": "T", "reason": "R", "new_bill": True})

    def test_a_refused_change_leaves_the_contract_as_it_was(self):
        c = self.signed()
        ask = {"id": c, "title": "More time", "reason": "Rain", "days": 5}
        self.wrong({"days": "contract_change_nothing"}, self.staff, "contracts.change.propose", {**ask, "days": 0})
        one = self.staff("contracts.change.propose", ask)["changes"][0]["id"]
        self.refused("contract_change_open", self.staff, "contracts.change.propose", ask)
        self.work("answer_change", {"id": c, "change": one, "agree": False, "reason": "Not enough"})
        self.refused("contract_change_finished", self.work, "answer_change", {"id": c, "change": one, "agree": True})
        shown = self.show(c)
        self.assertEqual((shown["ends_on"], shown["changes"][0]["answer"]), (self.day(30), "Not enough"))
        self.staff("approvals.flow.clear", {"subject_type": "contracts.change"})
        two = self.staff("contracts.change.propose", ask)["changes"][1]["id"]
        self.assertEqual(len(self.work("show", {"id": c})["changes"]), 1)  # not approved yet
        for act, data in (("answer_change", {"agree": True}), ("change", {})):
            self.refused("no_such_contract_change", self.work, act, {"id": c, "change": two, **data}, error=NotFound)
        self.staff("contracts.change.take_back", {"id": c, "change": two})

    # -- payments ---------------------------------------------------------------------------------------------------
    def test_payments_never_pass_what_is_payable(self):
        c = self.signed()
        x = self.certified(c, concrete="10")["id"]  # 90,000 + 18%
        self.wrong({"amount": "contract_paid_too_much"}, self.pay, c, x, "106200.01")
        for amount in ("0", "-1", "1.001", "NaN", "x"):
            self.wrong({"amount": "invalid_contract_amount"}, self.pay, c, x, amount)
        self.wrong({"paid_on": "contract_day_wrong"}, self.pay, c, x, "1", paid_on=self.day(1))
        self.pay(c, x, "100000", reference="CRDB 9")
        out = self.pay(c, x, "6200", kind="tax")
        self.assertEqual((out["paid"], self.show(c)["so_far"]["unpaid"]), ("106200.00", "0.00"))
        self.wrong({"amount": "contract_paid_too_much"}, self.pay, c, x, "0.01")
        first = next(p["id"] for p in out["payments"] if p["kind"] == "money")
        out = self.staff("contracts.payment.void", {"id": c, "payment": first, "reason": "Wrong account"})
        self.assertEqual(out["paid"], "6200.00")
        self.refused("contract_payment_void", self.staff, "contracts.payment.void",
                     {"id": c, "payment": first, "reason": "Again"})
        self.assertEqual(self.told(self.asha, "paid"), 3)

    def test_staff_are_reminded_of_what_is_not_paid_on_its_day(self):
        c = self.signed(payment_days=5)
        one, two = self.certified(c, concrete="5")["id"], self.certified(c, concrete="10")["id"]
        self.pay(c, one, "53100")
        jobs = Job.objects.filter(operation="contracts.contract.remind", input__what="due", status="queued")
        self.assertEqual(jobs.count(), 2)
        jobs.update(run_at=clock.now())
        self.settle()
        self.assertEqual(self.told(self.boss, "due"), 1)
        self.assertIsNotNone(two)

    # -- ending -----------------------------------------------------------------------------------------------------
    def test_the_final_certificate_waits_for_the_defects_period(self):
        c = self.signed()
        self.refused("contract_not_completed", self.staff, "contracts.certificate.start", {"id": c, "kind": "final"})
        self.wrong({"on": "contract_day_wrong"}, self.complete, c, -1)
        self.complete(c, 3)
        self.assertEqual(self.complete(c, 2)["completed_on"], self.day(-2))  # put right
        self.refused("contract_defects_period", self.staff, "contracts.certificate.start", {"id": c, "kind": "final"})
        self.certified(c, concrete="10")
        self.refused("contract_completion_certified", self.complete, c, 1)

    def test_a_terminated_contract_is_settled_by_a_final_certificate(self):
        c = self.signed()
        self.certified(c, concrete="5")
        claim = self.claimed(c, concrete="6")
        self.staff("contracts.contract.terminate", {"id": c, "reason": "Left the site"})
        self.refused("contract_is_terminated", self.work, "claim", {"id": c})
        self.refused("contract_only_final", self.cert, "certify", c, claim)
        self.cert("remove", c, claim)
        self.refused("contract_only_final", self.staff, "contracts.certificate.start", {"id": c})
        x = self.staff("contracts.certificate.start", {"id": c, "kind": "final"})["id"]
        self.cert("value", c, x, deductions=[{"title": "Clearing up", "amount": "2000"}])
        self.assertEqual(self.cert("certify", c, x)["statement"]["due"], "3000.00")  # the retention, less that
        self.assertEqual((self.show(c)["status"], self.told(self.asha, "terminated")), ("closed", 1))

    # -- who may ----------------------------------------------------------------------------------------------------
    def test_another_s_contract_is_out_of_reach(self):
        c = self.signed()
        x = self.claimed(c, concrete="5")
        change = self.staff("contracts.change.propose", {"id": c, "title": "T", "reason": "R", "days": 1})
        change = change["changes"][0]["id"]
        for operation, data in (("show", {}), ("answer", {"accept": True}), ("claim", {}),
                                ("certificate", {"certificate": x}), ("save_claim", {"certificate": x, "note": "x"}),
                                ("submit_claim", {"certificate": x}), ("remove_claim", {"certificate": x}),
                                ("change", {"change": change}), ("answer_change", {"change": change, "agree": True})):
            for who in (self.baraka, self.chiku):
                with self.subTest(operation):
                    self.refused("no_such_contract", self.work, operation, {"id": c, **data}, who, error=NotFound)
        self.refused("no_such_contract", self.call, "contracts.contract.show", {"id": c}, self.baraka, self.other,
                     error=NotFound)
        self.refused("no_such_contract", self.call, "contracts.contract.show", {"id": c}, self.asha, self.firm,
                     error=NotFound)  # the contractor is not staff
        second = self.signed()
        self.refused("no_such_certificate", self.cert, "show", second, x, error=NotFound)
        self.refused("no_such_contract_change", self.staff, "contracts.change.show", {"id": second, "change": change},
                     error=NotFound)
        self.assertEqual(self.work("list", {}, self.baraka)["items"], [])
        self.assertEqual(len(self.work("list", {})["items"]), 2)

    def test_the_contractor_s_people_do_not_value_certify_or_pay(self):
        c = self.signed()
        x = self.certified(c, concrete="5")["id"]
        y = self.claimed(c, concrete="6")
        self.join(self.boss, self.firm)
        for act, data in (("contracts.certificate.value", {"certificate": y, "remarks": "x"}),
                          ("contracts.certificate.certify", {"certificate": y}),
                          ("contracts.contract.complete", {"on": self.day(0)}),
                          ("contracts.payment.record", {"certificate": x, "amount": "1", "paid_on": self.day(0)})):
            with self.subTest(act):
                self.refused("contract_contractor_s_own", self.staff, act, {"id": c, **data})

    def test_a_manager_values_but_does_not_certify_or_pay(self):
        c = self.signed()
        x = self.claimed(c, concrete="5")
        self.cert("value", c, x, self.clerk, remarks="Fine")
        with self.assertRaises(Forbidden):
            self.cert("certify", c, x, self.clerk)
        self.cert("certify", c, x)
        with self.assertRaises(Forbidden):
            self.staff("contracts.payment.record", {"id": c, "certificate": x, "amount": "1",
                                                    "paid_on": self.day(0)}, self.clerk)

    def test_an_accountant_sees_contracts_and_records_payments_but_values_nothing(self):
        books = self.person("Books")
        self.join(books, self.office)
        self.grant(books, "accountant", self.office)
        c = self.signed()
        x = self.certified(c, concrete="5")["id"]
        self.assertEqual(self.staff("contracts.contract.show", {"id": c}, books)["id"], c)
        self.staff("contracts.payment.record", {"id": c, "certificate": x, "amount": "1", "paid_on": self.day(0)}, books)
        y = self.claimed(c, concrete="6")
        for act in ("value", "certify"):
            with self.subTest(act), self.assertRaises(Forbidden):
                self.cert(act, c, y, books)

    def test_work_under_a_contract_is_not_measured_around_it(self):
        c = self.signed()
        x = self.claimed(c, concrete="5")
        key = str(m.Certificate.objects.get(id=x).measurement_id)
        for operation in ("set", "finish", "remove"):
            self.refused("boq_measured_elsewhere", self.staff, f"boq.measurement.{operation}", {"id": key})

    # -- a person as the contractor ---------------------------------------------------------------------------------
    def test_a_person_works_as_themself_and_their_words_are_erased(self):
        c = self.signed(self.chiku)
        x = self.work("claim", {"id": c}, self.chiku)["id"]
        file = self.file(self.chiku)
        seen = self.work("save_claim", {"id": c, "certificate": x, "quantities": self.done(c, concrete="5"),
                                        "note": "Call me", "documents": [file]}, self.chiku)
        self.assertEqual([d["id"] for d in seen["documents"]], [file])
        self.work("submit_claim", {"id": c, "certificate": x}, self.chiku)
        self.assertEqual([d["id"] for d in self.cert("show", c, x)["documents"]], [file])
        self.cert("certify", c, x)
        self.assertEqual(self.told(self.chiku, "certified"), 1)
        data = next(d for d in personal_data.all() if d.name == "contracts.contracts")
        with system_context(self.root.id) as ctx:
            given = data.export(ctx, self.chiku.id)["contracts"][0]["certificates"][0]
            self.assertEqual((given["note"], given["payable"]), ("Call me", "53100.00"))
            data.erase(ctx, self.chiku.id)
        kept = m.Certificate.objects.get(id=x)
        self.assertEqual((kept.note, kept.documents, kept.payable), ("", [], D("53100.00")))


@plugin("till")
class Till(Provider):
    """A provider whose payer confirms at once, or whose answer comes later."""

    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer, self.places = "succeeded", []

    def collect(self, ctx, charge):
        self.places.append(str(ctx.container.id))
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer)


class Online(Steps):
    """Paying the contractor through billing."""

    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)

    def online(self, c, x, by=None, **data):
        return self.staff("contracts.payment.online", {"id": c, "certificate": x, "phone": "+255712000001", **data}, by)

    def progress(self, c, x, payment):
        return self.staff("contracts.payment.progress", {"id": c, "certificate": x, "payment": payment})

    def invoices(self):
        return self.call("billing.invoice.list", None, self.asha, self.firm)["items"]

    def late(self, status="succeeded"):
        """The provider answers for the payment it was asked for."""
        p = Collected.objects.get(status__in=["sent", "expired"])
        with self.captureOnCommitCallbacks(execute=True), system_context(p.container_id) as there:
            payments.settle(there, p.id, Outcome(succeeded=status == "succeeded", detail="No"))
        self.settle()

    def test_a_certificate_is_paid_to_the_contractor_and_recorded(self):
        c = self.signed()
        x = self.certified(c, concrete="5")  # 53,100 with VAT
        self.assertEqual(x["online"], {"methods": ["mobile_money"], "waiting": False})
        x = x["id"]
        self.pay(c, x, "3100", kind="tax")
        made = self.online(c, x, amount="20000")
        now = self.progress(c, x, made["payment"])
        self.assertEqual((now["status"], now["recorded"]), ("verified", True))
        self.assertEqual(self.till.places, [self.firm["id"]])
        (inv,) = self.invoices()
        self.assertEqual((inv["total"], inv["balance"], inv["customer_place"]), ("53100.00", "30000.00", self.office["id"]))
        self.pay(c, x, "10000", method="Bank")
        self.online(c, x)  # the rest
        seen = self.cert("show", c, x)
        self.assertEqual((seen["paid"], seen["online"]["methods"]), ("53100.00", []))
        self.assertEqual(sorted((p["amount"], p["online"]) for p in seen["payments"]),
                         [("10000.00", False), ("20000.00", True), ("20000.00", True), ("3100.00", False)])
        self.assertEqual([i["status"] for i in self.invoices()], ["paid"])
        self.refused("contract_paid_up", self.online, c, x)
        self.assertEqual(self.told(self.asha, "paid"), 4)
        self.assertEqual(self.told(self.boss, "paid"), 2)
        self.assertFalse(Notification.objects.filter(type__startswith="billing.").exists())  # contracts tells them

    def test_nothing_is_paid_twice_while_one_waits(self):
        c = self.signed()
        x = self.certified(c, concrete="5")["id"]
        self.till.answer = "sent"
        made = self.online(c, x)
        self.assertTrue(self.cert("show", c, x)["online"]["waiting"])
        self.refused("payment_waiting", self.online, c, x)
        self.refused("payment_waiting", self.pay, c, x, "53100")
        self.late("failed")
        now = self.progress(c, x, made["payment"])
        self.assertEqual((now["status"], now["recorded"]), ("failed", False))
        self.assertEqual(self.cert("show", c, x)["paid"], "0.00")
        self.pay(c, x, "53100")
        self.assertEqual(self.invoices()[0]["status"], "paid")

    def test_money_that_comes_after_all_is_recorded_even_past_what_was_due(self):
        c = self.signed()
        x = self.certified(c, concrete="5")["id"]
        self.till.answer = "sent"
        self.online(c, x)
        Collected.objects.update(status="expired")
        self.pay(c, x, "53100")
        self.late()
        self.assertEqual(self.cert("show", c, x)["paid"], "106200.00")
        self.assertEqual(self.show(c)["so_far"]["unpaid"], "-53100.00")

    def test_voiding_frees_the_invoice_and_online_money_is_not_voided(self):
        c = self.signed()
        x = self.certified(c, concrete="5")["id"]
        self.online(c, x, amount="100")
        self.pay(c, x, "53000")
        by_hand, online = sorted(self.cert("show", c, x)["payments"], key=lambda p: p["online"])
        self.refused("contract_payment_online", self.staff, "contracts.payment.void",
                     {"id": c, "payment": online["id"], "reason": "No"})
        self.staff("contracts.payment.void", {"id": c, "payment": by_hand["id"], "reason": "Typed wrong"})
        self.assertEqual(self.invoices()[0]["balance"], "53000.00")
        self.refused("invoice_managed", self.call, "billing.invoice.void",
                     {"id": self.invoices()[0]["id"], "reason": "No"}, self.asha, self.firm)

    def test_who_may_pay_and_how_much(self):
        c = self.signed()
        x = self.certified(c, concrete="5")["id"]
        self.wrong({"amount": "contract_paid_too_much"}, self.online, c, x, amount="53100.01")
        self.refused("contract_not_online", self.online, c, x, method="card")
        with self.assertRaises(Forbidden):
            self.online(c, x, self.clerk)
        self.join(self.asha, self.office)
        self.grant(self.asha, "owner", self.office)
        self.refused("contract_contractor_s_own", self.online, c, x, self.asha)
        self.assertEqual(self.invoices(), [])

    def test_a_person_or_a_firm_with_no_provider_is_paid_another_way(self):
        c = self.signed(self.chiku)
        x = self.certified(c, self.chiku, concrete="5")
        self.assertEqual(x["online"]["methods"], [])
        self.refused("contract_not_online", self.online, c, x["id"])
        c = self.signed()
        x = self.certified(c, concrete="5")
        self.till.methods = ()
        self.assertEqual(self.cert("show", c, x["id"])["online"]["methods"], [])
        self.refused("contract_not_online", self.online, c, x["id"])


def rules_zone():
    from zoneinfo import ZoneInfo
    return ZoneInfo("Africa/Dar_es_Salaam")
