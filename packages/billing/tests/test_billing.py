from contextlib import ExitStack
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, Unauthenticated, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.billing.application import personal
from siliconie.billing.infrastructure.models import Instalment
from siliconie.billing.interface import api
from siliconie.payments.infrastructure.models import Payment as Collected
from siliconie.payments.interface.providers import Provider, Started
from support import BillingTestCase

REMIND, OVERDUE = "billing.instalment.remind", "billing.instalment.overdue"
DAR = ZoneInfo("Africa/Dar_es_Salaam")  # billing's default time zone for a place


def today():
    """Today where the places in these tests are, as billing counts it (not the computer's day)."""
    return datetime.now(DAR).date()


@plugin("till")
class Till(Provider):
    """A provider whose payer confirms at once, or whose answer comes later."""

    label = "Till"
    methods = ("mobile_money",)
    refunds = True

    def __init__(self):
        self.answer, self.charges, self.refunds_ = "succeeded", [], []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer)

    def refund(self, ctx, refund):
        self.refunds_.append(refund)
        return Started(provider_ref=f"r-{refund.id[:8]}", status="succeeded")


class Base(BillingTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def mine(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def draft(self, **extra):
        data = {"currency": "TZS", "customer": str(self.asha.id),
                "lines": [{"description": "Room, 2 nights", "quantity": "2", "unit_price": "50000",
                           "tax_rate": "18"},
                          {"description": "Breakfast", "quantity": "2", "unit_price": "7500"}], **extra}
        return self.manage("billing.invoice.create", data)

    def issued(self, **extra):
        return self.manage("billing.invoice.issue", {"id": self.draft(**extra)["id"]})

    def inbox(self, token):
        return [n["title"] for n in self.call("notifications.inbox.list", token=token)["items"]]


class Layers(LayerTests):
    package = "siliconie.billing"


class Places(Base):
    """Invoices one place sends another."""

    def setUp(self):
        super().setUp()
        self.zuri, self.zuri_token, self.shop = self.owner("Zuri")

    def theirs(self, operation, data=None):
        return self.call(operation, data, token=self.zuri_token, container=self.shop["id"], audience="manage")

    def billed(self, **extra):
        return self.issued(customer=None, customer_place=self.shop["id"], **extra)

    def refused(self, code, act, *args, **kwargs):
        with self.assertRaises((Conflict, NotFound)) as caught:
            act(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_the_place_sees_pays_and_reports(self):
        waits = self.draft(customer=None, customer_place=self.shop["id"])
        self.assertEqual(self.theirs("billing.received.list")["items"], [])
        self.refused("invoice_not_found", self.theirs, "billing.received.show", {"id": waits["id"]})
        inv = self.manage("billing.invoice.issue", {"id": waits["id"]})
        self.assertEqual((inv["customer"], inv["customer_place"], inv["customer_name"]),
                         (None, self.shop["id"], "Zuri Co"))
        self.assertIn(f"Invoice {inv['number']}", self.inbox(self.zuri_token))
        found = self.theirs("billing.received.list", {"unpaid": True})["items"]
        self.assertEqual([(i["id"], i["from"]["name"]) for i in found], [(inv["id"], "Boss Co")])
        self.assertIsNone(self.theirs("billing.received.show", {"id": inv["id"]})["token"])
        self.assertEqual(self.mine("billing.invoice.mine", token=self.zuri_token)["items"], [])  # not theirs as a person
        self.refused("invoice_not_found", self.manage, "billing.received.show", {"id": inv["id"]})

        paid = self.theirs("billing.received.pay", {"id": inv["id"], "phone": "+255712000001", "amount": "33000"})
        self.assertEqual(paid["amount"], "33000.00")
        now = self.theirs("billing.received.payment", {"id": inv["id"], "payment": paid["id"]})
        self.assertEqual(now["status"], "verified")
        told = self.theirs("billing.received.report", {"id": inv["id"], "method": "bank_transfer", "reference": "T1"})
        self.assertEqual(self.manage("billing.payment.confirm", {"id": told["id"]})["status"], "paid")
        self.assertEqual(self.theirs("billing.received.list", {"unpaid": True})["items"], [])
        self.assertIn("Payment received", self.inbox(self.zuri_token))

    def test_one_payment_at_a_time(self):
        inv = self.billed()
        self.till.answer = "sent"
        pay = {"id": inv["id"], "phone": "+255712000001"}
        self.theirs("billing.received.pay", pay)
        self.refused("payment_waiting", self.theirs, "billing.received.pay", pay)
        Collected.objects.update(status="expired")  # its provider never answered
        self.till.answer = "succeeded"
        self.theirs("billing.received.pay", pay)
        self.assertEqual(self.manage("billing.invoice.show", {"id": inv["id"]})["status"], "paid")

    def test_a_person_or_another_place_never_both(self):
        for given, code in (({"customer_place": self.shop["id"]}, "customer_person_or_place"),
                            ({"customer": None, "customer_place": self.org["id"]}, "customer_not_found"),
                            ({"customer": None, "customer_place": str(self.asha.id)}, "customer_not_found")):
            with self.assertRaises(Invalid) as caught:
                self.draft(**given)
            self.assertEqual(caught.exception.fields, {"customer_place": code})

    def test_nobody_else_is_asked_to_pay_it_or_claims_it(self):
        inv = self.billed()
        self.refused("invoice_to_a_place", self.mine, "billing.public.ask", {"token": inv["token"]})

    def test_a_manager_sees_what_the_place_was_sent_and_does_not_pay(self):
        inv = self.billed()
        juma, token = self.person("Juma")
        self.grant_command(juma, "manager", self.shop["id"])
        def as_juma(operation, data):
            return self.call(operation, data, token=token, container=self.shop["id"], audience="manage")
        self.assertEqual(as_juma("billing.received.show", {"id": inv["id"]})["id"], inv["id"])
        with self.assertRaises(Forbidden):
            as_juma("billing.received.pay", {"id": inv["id"], "phone": "+255712000001"})

    def test_payments_of_a_managed_invoice_are_kept_by_its_package(self):
        with system_context(UUID(self.org["id"])) as there:
            made = api.bill(there, {"currency": "TZS", "customer_place": UUID(self.shop["id"]), "managed": True,
                                    "lines": [{"description": "Work", "quantity": "1", "unit_price": "1000"}]})
        inv = made["id"]
        for act, operation, data in (
                (self.manage, "billing.payment.record", {"invoice": str(inv), "method": "cash"}),
                (self.manage, "billing.invoice.void", {"id": str(inv), "reason": "No"}),
                (self.theirs, "billing.received.report", {"id": str(inv), "method": "cash"}),
                (self.theirs, "billing.received.pay", {"id": str(inv), "phone": "+255712000001"})):
            self.refused("invoice_managed", act, operation, data)
        with system_context(UUID(self.org["id"])) as there:
            p = api.settle(there, inv, Decimal("400"), "other")
        self.refused("invoice_managed", self.manage, "billing.payment.cancel", {"id": str(p), "reason": "No"})
        with system_context(UUID(self.org["id"])) as there:
            self.assertEqual(api.invoice(inv)["balance"], "600.00")
            api.unsettle(there, p, "Mistake")
            self.assertEqual(api.invoice(inv)["balance"], "1000.00")
            self.till.answer = "sent"
            api.pay(there, inv, "+255712000001", person=self.zuri.id)
            self.refused("payment_waiting", api.settle, there, inv, Decimal("1000"), "other")
        self.assertEqual(self.inbox(self.zuri_token), [])


class Invoices(Base):
    def test_totals_come_from_the_lines_and_issuing_numbers_the_invoice(self):
        inv = self.draft()
        self.assertEqual((inv["status"], inv["number"], inv["subtotal"], inv["tax_total"], inv["total"]),
                         ("draft", "", "115000.00", "18000.00", "133000.00"))
        self.assertEqual(inv["lines"][0]["tax"], "18000.00")
        self.assertEqual(self.mine("billing.invoice.mine")["items"], [])  # a draft is not the customer's yet
        changed = self.manage("billing.invoice.update", {"id": inv["id"], "notes": "Thank you"})
        self.assertEqual((changed["notes"], changed["total"]), ("Thank you", "133000.00"))
        first = self.manage("billing.invoice.issue", {"id": inv["id"]})
        year = today().year
        self.assertEqual((first["status"], first["number"], first["balance"]),
                         ("issued", f"INV-{year}-0001", "133000.00"))
        self.assertEqual([i["label"] for i in first["instalments"]], ["Full payment"])
        self.assertEqual(self.issued()["number"], f"INV-{year}-0002")
        with self.assertRaises(Conflict) as refused:
            self.manage("billing.invoice.update", {"id": inv["id"], "notes": "Too late"})
        self.assertEqual(refused.exception.code, "invoice_not_draft")
        self.assertIn(f"Invoice INV-{year}-0001", self.inbox(self.asha_token))
        mine = self.mine("billing.invoice.mine")["items"]
        self.assertEqual(len(mine), 2)
        seen = self.mine("billing.invoice.view", {"id": inv["id"]})
        self.assertEqual((seen["from"]["name"], seen["total"]), ("Boss Co", "133000.00"))

    def test_bad_drafts_are_refused(self):
        with self.assertRaises(Invalid) as refused:
            self.draft(lines=[{"description": "", "quantity": "1", "unit_price": "10"}])
        self.assertEqual(refused.exception.fields, {"lines.0.description": "required"})
        with self.assertRaises(Invalid) as refused:
            self.draft(lines=[{"description": "Tea", "quantity": "1", "unit_price": "10", "tax_rate": "120"}])
        self.assertEqual(refused.exception.fields, {"lines.0.tax_rate": "invalid_tax_rate"})
        with self.assertRaises(Invalid) as refused:
            self.draft(schedule=[{"amount": "1000"}, {"amount": "1000"}])
        self.assertEqual(refused.exception.fields, {"schedule": "schedule_not_total"})
        empty = self.manage("billing.invoice.create", {"currency": "TZS"})
        with self.assertRaises(Conflict) as refused:
            self.manage("billing.invoice.issue", {"id": empty["id"]})
        self.assertEqual(refused.exception.code, "invoice_empty")
        self.manage("billing.invoice.delete", {"id": empty["id"]})
        with self.assertRaises(NotFound):
            self.manage("billing.invoice.show", {"id": empty["id"]})

    def test_a_schedule_splits_the_total_and_payments_fill_it_in_order(self):
        soon = today() + timedelta(days=10)
        inv = self.issued(due_date=(soon + timedelta(days=20)).isoformat(), schedule=[
            {"label": "Deposit", "percent": "30", "due_date": soon.isoformat()},
            {"label": "Balance"}])
        deposit, balance = inv["instalments"]
        self.assertEqual((deposit["amount"], balance["amount"]), ("39900.00", "93100.00"))
        paid = self.manage("billing.payment.record", {"invoice": inv["id"], "method": "cash", "amount": "50000"})
        self.assertEqual((paid["status"], paid["amount_paid"], paid["balance"]),
                         ("partially_paid", "50000.00", "83000.00"))
        self.assertEqual([(i["status"], i["paid"]) for i in paid["instalments"]],
                         [("paid", "39900.00"), ("partially_paid", "10100.00")])
        with self.assertRaises(Invalid) as refused:
            self.manage("billing.payment.record", {"invoice": inv["id"], "method": "cash", "amount": "90000"})
        self.assertEqual(refused.exception.fields, {"amount": "more_than_balance"})
        with self.assertRaises(Conflict) as refused:
            self.manage("billing.invoice.void", {"id": inv["id"], "reason": "Mistake"})
        self.assertEqual(refused.exception.code, "invoice_has_payments")
        done = self.manage("billing.payment.record", {"invoice": inv["id"], "method": "bank_transfer",
                                                      "reference": "TRX-1"})
        self.assertEqual((done["status"], done["balance"]), ("paid", "0.00"))
        self.assertIn("Payment received", self.inbox(self.asha_token))
        cash = done["payments"][0]
        back = self.manage("billing.payment.cancel", {"id": cash["id"], "reason": "Recorded twice"})
        self.assertEqual((back["status"], back["balance"]), ("partially_paid", "50000.00"))

    def test_voiding_tells_the_customer_and_closes_the_invoice(self):
        inv = self.issued()
        out = self.manage("billing.invoice.void", {"id": inv["id"], "reason": "Booked twice"})
        self.assertEqual((out["status"], out["balance"], out["void_reason"]), ("void", "0.00", "Booked twice"))
        self.assertTrue(any("cancelled" in t for t in self.inbox(self.asha_token)))
        with self.assertRaises(Conflict) as refused:
            self.manage("billing.payment.record", {"invoice": inv["id"], "method": "cash"})
        self.assertEqual(refused.exception.code, "invoice_not_open")

    def test_a_waived_instalment_counts_as_settled(self):
        inv = self.issued(schedule=[{"label": "Now", "amount": "100000"}, {"label": "Later"}])
        self.manage("billing.payment.record", {"invoice": inv["id"], "method": "cash", "amount": "100000"})
        later = inv["instalments"][1]
        out = self.manage("billing.instalment.waive", {"id": later["id"]})
        self.assertEqual((out["status"], out["balance"], out["waived"]), ("paid", "0.00", "33000.00"))

    def test_the_summary_says_what_is_owed_and_overdue(self):
        past = today() - timedelta(days=3)
        inv = self.issued(issue_date=(past - timedelta(days=5)).isoformat(), due_date=past.isoformat())
        self.manage("billing.payment.record", {"invoice": inv["id"], "method": "cash", "amount": "33000"})
        self.draft()
        totals = self.manage("billing.summary")["currencies"]["TZS"]
        self.assertEqual(totals, {"outstanding": "100000.00", "overdue": "100000.00", "open": 1,
                                  "received_30_days": "33000.00"})


class Payments(Base):
    def test_a_reported_payment_counts_once_the_place_confirms_it(self):
        inv = self.issued()
        reported = self.mine("billing.payment.report", {"id": inv["id"], "method": "bank_transfer",
                                                        "amount": "33000", "reference": "CRDB-77"})
        self.assertEqual((reported["status"], reported["counted"]), ("reported", False))
        self.assertIn("Payment to confirm", self.inbox(self.boss_token))
        shown = self.manage("billing.invoice.show", {"id": inv["id"]})
        self.assertEqual(shown["balance"], "133000.00")
        out = self.manage("billing.payment.confirm", {"id": reported["id"]})
        self.assertEqual((out["status"], out["balance"]), ("partially_paid", "100000.00"))
        verified = self.manage("billing.payment.verify", {"id": reported["id"]})
        self.assertEqual(verified["payments"][0]["status"], "verified")
        with self.assertRaises(Conflict) as refused:
            self.manage("billing.payment.confirm", {"id": reported["id"]})
        self.assertEqual(refused.exception.code, "payment_cannot_move")
        bob, bob_token = self.person("Bob")
        with self.assertRaises(NotFound):
            self.mine("billing.payment.report", {"id": inv["id"], "method": "cash"}, token=bob_token)

    def test_anyone_with_the_link_pays_online(self):
        inv = self.issued()
        token = self.mine("billing.invoice.view", {"id": inv["id"]})["token"]
        shown = self.call("billing.public.show", {"token": token})
        self.assertEqual((shown["number"], shown["balance"]), (inv["number"], "133000.00"))
        self.assertIn("mobile_money", shown["methods"])
        paid = self.call("billing.public.pay", {"token": token, "phone": "0754000111", "amount": "33000"})
        self.assertEqual((paid["status"], paid["counted"]), ("verified", True))
        self.assertEqual(str(self.till.charges[0].amount), "33000.00")
        status = self.call("billing.public.payment", {"token": token, "payment": paid["id"]})
        self.assertEqual(status["status"], "verified")
        self.assertIn("Money in", self.inbox(self.boss_token))
        self.till.answer = "failed"
        failed = self.call("billing.public.pay", {"token": token, "phone": "0754000111"})
        self.assertEqual(failed["status"], "failed")
        shown = self.manage("billing.invoice.show", {"id": inv["id"]})
        self.assertEqual((shown["status"], shown["balance"]), ("partially_paid", "100000.00"))
        with self.assertRaises(NotFound):
            self.call("billing.public.show", {"token": "nope"})

    def test_what_was_paid_online_goes_back_through_the_payments_that_took_it(self):
        from decimal import Decimal

        from siliconie.billing.interface import api
        from siliconie.kernel.isolation import system_context

        inv = self.issued()
        token = self.mine("billing.invoice.view", {"id": inv["id"]})["token"]
        self.call("billing.public.pay", {"token": token, "phone": "0754000111", "amount": "33000"})
        self.call("billing.public.pay", {"token": token, "phone": "0754000222", "amount": "20000"})
        self.manage("billing.payment.record", {"invoice": inv["id"], "amount": "10000", "method": "cash"})
        with system_context(self.org["id"]) as there:
            self.assertEqual(api.refundable(there, inv["id"]), Decimal("53000.00"))  # not the cash
            sent = api.refund(there, inv["id"], Decimal("25000"), "Order called off")
            self.assertEqual([(r["amount"], r["status"]) for r in sent],
                             [("20000.00", "succeeded"), ("5000.00", "succeeded")])  # newest first
            self.assertEqual([r.account for r in self.till.refunds_], ["0754000222", "0754000111"])
            self.assertEqual(api.refundable(there, inv["id"]), Decimal("28000.00"))
            self.assertEqual(api.refund(there, inv["id"], Decimal("90000"), "Rest")[0]["amount"], "28000.00")
            self.assertEqual(api.refund(there, inv["id"], Decimal("1"), "Nothing left"), [])
        shown = self.call("billing.public.show", {"token": token})
        self.assertEqual(shown["refunded"], "53000.00")
        self.assertEqual(sorted(p["refunded"] for p in shown["payments"]), ["0.00", "20000.00", "33000.00"])
        self.assertEqual(self.manage("billing.invoice.show", {"id": inv["id"]})["refunded"], "53000.00")

    def test_an_answer_that_comes_later_settles_the_payment(self):
        inv = self.issued()
        token = self.mine("billing.invoice.view", {"id": inv["id"]})["token"]
        self.till.answer = "pending"
        started = self.call("billing.public.pay", {"token": token, "phone": "0754000111"})
        self.assertEqual(started["status"], "initiated")
        self._settle(self.till.charges[0].id)
        self.assertEqual(self.manage("billing.invoice.show", {"id": inv["id"]})["status"], "paid")

    def test_others_pay_an_invoice_through_pay_for_me(self):
        self.as_system("kernel.settings.set", {"key": "paylink.pfm_enabled", "value": True}, container=self.org["id"])
        inv = self.issued()
        token = self.mine("billing.invoice.view", {"id": inv["id"]})["token"]
        with self.assertRaises(Unauthenticated):
            self.call("billing.public.ask", {"token": token})
        asked = self.mine("billing.public.ask", {"token": token, "amount": "33000", "message": "Help me"})
        self.assertEqual((asked["status"], asked["method"], asked["amount"]), ("initiated", "pay_for_me", "33000.00"))
        slug = asked["request"]["slug"]
        self.assertEqual(asked["reference"], slug)
        page = self.call("paylink.pfm.public.show", {"slug": slug})
        self.assertEqual((page["title"], page["target"]), (f"Invoice {inv['number']}", "33000.00"))
        with self.assertRaises(Conflict):  # paid through the link, never recorded by hand
            self.manage("billing.payment.record", {"invoice": inv["id"], "method": "pay_for_me"})
        self.call("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000111", "amount": "20000"})
        self.assertEqual(self.manage("billing.invoice.show", {"id": inv["id"]})["balance"], "133000.00")
        self.call("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000222", "amount": "13000"})
        shown = self.manage("billing.invoice.show", {"id": inv["id"]})
        self.assertEqual((shown["status"], shown["balance"]), ("partially_paid", "100000.00"))
        self.assertEqual(shown["payments"][0]["status"], "verified")

        again = self.mine("billing.public.ask", {"token": token})
        self.assertEqual(again["amount"], "100000.00")
        self.mine("paylink.pfm.cancel", {"slug": again["request"]["slug"]})
        shown = self.manage("billing.invoice.show", {"id": inv["id"]})
        failed = next(p for p in shown["payments"] if p["id"] == again["id"])
        self.assertEqual((failed["status"], failed["failure"]), ("failed", "The Pay For Me request was called off."))
        self.assertEqual(shown["balance"], "100000.00")

    def test_a_customer_keeps_an_invoice_made_out_to_their_proved_email(self):
        from siliconie.identity.models import Identifier

        email = Identifier.objects.get(person=self.asha).value
        inv = self.manage("billing.invoice.issue", {"id": self.draft(customer=None, customer_name="Asha",
                                                                         customer_email=email.upper())["id"]})
        token = self.manage("billing.invoice.show", {"id": inv["id"]})["token"]
        juma, juma_token = self.person("Juma")
        for who, claimable in ((None, False), (juma_token, False), (self.asha_token, True)):
            shown = self.call("billing.public.show", {"token": token}, token=who)
            self.assertEqual((shown["yours"], shown["claimable"]), (False, claimable))
        with self.assertRaises(Unauthenticated):
            self.call("billing.public.claim", {"token": token})
        with self.assertRaises(Conflict) as refused:
            self.call("billing.public.claim", {"token": token}, token=juma_token)
        self.assertEqual(refused.exception.code, "invoice_not_yours")
        self.assertEqual(self.mine("billing.invoice.mine")["items"], [])
        self.mine("billing.public.claim", {"token": token})
        self.assertEqual([i["id"] for i in self.mine("billing.invoice.mine")["items"]], [inv["id"]])
        shown = self.call("billing.public.show", {"token": token}, token=self.asha_token)
        self.assertEqual((shown["yours"], shown["claimable"]), (True, False))
        with self.assertRaises(Conflict):  # it is Asha's now
            self.call("billing.public.claim", {"token": token}, token=juma_token)

    def _settle(self, payment_id):
        """The provider says the charge went through, as a callback would."""
        from uuid import UUID

        from siliconie.kernel.isolation import system_context
        from siliconie.payments.application import payments
        from siliconie.payments.interface.providers import Outcome

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                payments.settle(ctx, UUID(str(payment_id)), Outcome(succeeded=True))
        self.settle()


class Reminders(Base):
    def test_customers_are_reminded_before_and_told_after_an_instalment_is_due(self):
        soon = today() + timedelta(days=10)
        inv = self.issued(due_date=soon.isoformat())
        i = inv["instalments"][0]["id"]
        self.assertEqual(self.as_system(REMIND, {"id": i}, container=self.org["id"])["outcome"], "reminded")
        self.assertEqual(self.as_system(REMIND, {"id": i}, container=self.org["id"])["outcome"], "done")
        self.assertIn("Full payment due soon", self.inbox(self.asha_token))
        self.assertEqual(self.as_system(OVERDUE, {"id": i}, container=self.org["id"])["outcome"], "not_due")
        Instalment.objects.filter(id=i).update(due_date=today() - timedelta(days=1))
        self.assertEqual(self.as_system(OVERDUE, {"id": i}, container=self.org["id"])["outcome"], "told")
        self.assertIn("Payment overdue", self.inbox(self.asha_token))
        self.assertTrue(any("is overdue" in t for t in self.inbox(self.boss_token)))
        self.manage("billing.payment.record", {"invoice": inv["id"], "method": "cash"})
        self.assertEqual(self.as_system(REMIND, {"id": i}, container=self.org["id"])["outcome"], "settled")

    def test_a_due_date_is_a_day_where_the_place_is(self):
        """At 01:30 in Dar es Salaam it is still yesterday in UTC: an instalment due yesterday is overdue there."""
        from siliconie.kernel.models import SettingValue
        from siliconie.kernel.settings import changed

        inv = self.issued(due_date=(today() + timedelta(days=10)).isoformat())
        i = inv["instalments"][0]["id"]
        Instalment.objects.filter(id=i).update(due_date=date(2026, 12, 14))
        just_after_midnight = datetime(2026, 12, 14, 22, 30, tzinfo=timezone.utc)  # 01:30 on the 15th in Dar
        with mock.patch("siliconie.billing.application.ports.now", return_value=just_after_midnight):
            SettingValue.objects.create(container_id=self.org["id"], key="billing.time_zone", value="UTC",
                                        updated_at=just_after_midnight)
            changed("billing.time_zone")
            self.assertEqual(self.as_system(OVERDUE, {"id": i}, container=self.org["id"])["outcome"], "not_due")
            SettingValue.objects.filter(key="billing.time_zone").delete()
            changed("billing.time_zone")
            self.assertEqual(self.as_system(OVERDUE, {"id": i}, container=self.org["id"])["outcome"], "told")
        with self.assertRaises(Invalid):
            self.manage("kernel.settings.set", {"key": "billing.time_zone", "value": "Mars/Olympus"})


class Personal(Base):
    def test_erasing_takes_the_persons_details_off_their_invoices(self):
        inv = self.issued(customer_email="asha@example.com")
        self.mine("billing.payment.report", {"id": inv["id"], "method": "cash", "amount": "1000"})
        mine = personal.export(None, self.asha.id)
        self.assertEqual(([i["email"] for i in mine["invoices"]], len(mine["payments"])), (["asha@example.com"], 1))
        self.assertEqual(personal.erase(None, self.asha.id), 2)
        shown = self.manage("billing.invoice.show", {"id": inv["id"]})
        self.assertEqual((shown["customer"], shown["customer_name"], shown["customer_email"]), (None, "", ""))
        self.assertEqual(personal.export(None, self.asha.id), {"invoices": [], "payments": []})
