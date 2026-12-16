from contextlib import ExitStack

from django.test import SimpleTestCase, override_settings

from siliconie.kernel import Conflict, registry
from siliconie.kernel.testing import LayerTests

from siliconie.payments.models import Payment
from siliconie.testpay.domain import rules
from siliconie.testpay.infrastructure.provider import TestPay
from support import PaymentsTestCase


@override_settings(DEBUG=True)
class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", TestPay()))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def setting(self, key, value):
        self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def collect(self, account, amount="15000"):
        return self.manage("payments.place.collect", {"amount": amount, "account": account})


class Charges(Base):
    def test_a_charge_succeeds_at_once_and_the_number_chooses_otherwise(self):
        paid = self.collect("0754 000 123")
        self.assertEqual((paid["status"], paid["provider"]), ("succeeded", "testpay"))
        refused = self.collect("0754123000")
        self.assertEqual((refused["status"], refused["detail"]),
                         ("failed", "This test number is refused (it ends in 000)."))
        said_no = self.collect("0754123111")
        self.assertEqual(said_no["status"], "failed")
        waiting = self.collect("0754123222")
        self.assertEqual(waiting["status"], "sent")

    def test_answering_later_settles_at_the_check(self):
        self.setting("testpay.answer", "later")
        p = self.collect("0754000123")
        self.assertEqual(p["status"], "sent")
        self.assertEqual(self.manage("payments.place.check", {"id": p["id"]})["status"], "succeeded")
        q = self.collect("0754000222")
        self.assertEqual(self.manage("payments.place.check", {"id": q["id"]})["status"], "sent")

    def test_payouts_and_refunds_move_nothing_but_settle(self):
        paid = self.collect("0754000123", "20000")
        refund = self.manage("payments.place.refund", {"id": paid["id"], "amount": "5000"})
        self.assertEqual((refund["status"], refund["provider"]), ("succeeded", "testpay"))
        self.assertTrue(Payment.objects.get(id=refund["id"]).provider_ref.startswith("test-ok-"))


class Readiness(Base):
    def test_it_is_ready_only_in_development_and_when_left_on(self):
        with override_settings(DEBUG=False), self.assertRaises(Conflict):
            self.collect("0754000123")
        self.setting("testpay.enabled", False)
        with self.assertRaises(Conflict):
            self.collect("0754000123")


class Layers(LayerTests):
    package = "siliconie.testpay"


class Rules(SimpleTestCase):
    def test_the_last_three_digits_choose_and_the_reference_keeps_it(self):
        self.assertEqual([rules.outcome_of(n) for n in ("0754 123 000", "+255754123111", "0754123222", "0754")],
                         [rules.DECLINE, rules.FAIL, rules.SILENT, rules.SUCCEED])
        ref = rules.reference(rules.FAIL, "a" * 32)
        self.assertEqual((len(ref) <= 100, rules.outcome_in(ref)), (True, rules.FAIL))
        self.assertEqual((rules.outcome_in("mp-1"), rules.outcome_in("test-odd-x")), ("", ""))
