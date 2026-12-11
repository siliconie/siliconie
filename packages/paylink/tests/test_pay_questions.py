from contextlib import ExitStack
from uuid import UUID

from siliconie.kernel import Conflict, registry
from siliconie.kernel.isolation import system_context
from siliconie.payments.application import payments
from siliconie.payments.interface.providers import Outcome

from support import PaylinkTestCase
from test_paylink import Till

QUESTIONS = [{"id": "name", "type": "short_text", "label": "Name", "required": True},
             {"id": "fee", "type": "pay", "label": "Fee", "required": True, "config": {"amount": "5000"}}]


class PayQuestions(PaylinkTestCase):
    """A form's pay question is paid to the place that owns the form, through PayLink's collector."""

    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        form = self.as_boss("form.form.create", {"title": "Registration"})
        self.as_boss("form.form.save", {"id": form["id"], "revision": 0, "sections": [], "questions": QUESTIONS})
        self.as_boss("form.form.update", {"id": form["id"], "audience": "public"})
        self.form = self.as_boss("form.form.publish", {"id": form["id"]})

    def as_boss(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"])

    def answer(self, **fee):
        return self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"], "answers": {
            "name": "Asha", "fee": {"account": "0754000111", **fee}}}, container=self.org["id"])

    def response(self, response_id):
        rows = self.as_boss("form.response.list", {"id": self.form["id"]})["items"]
        return next(r for r in rows if r["id"] == response_id)

    def test_an_answer_waits_for_its_payment_and_the_place_is_paid(self):
        self.till.answer = "sent"
        out = self.answer(amount="1")  # a fixed amount: what the payer says is ignored
        self.assertEqual(out["payment"], {"status": "waiting", "next_url": ""})
        self.assertEqual(self.till.charges[0].amount, 5000)
        self.assertEqual(self.till.charges[0].account, "0754000111")
        kept = self.response(out["id"])
        self.assertEqual(kept["answers"]["fee"], {"amount": "5000", "currency": "TZS", "method": "mobile_money",
                                                  "status": "waiting"})
        self.assertNotIn("0754000111", str(kept["answers"]))
        payment = self._payment(out["id"])
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(UUID(self.org["id"])) as ctx:
                payments.settle(ctx, payment, Outcome(succeeded=True))
        self.settle()
        self.assertEqual(self.call("form.fill.payment", {"id": self.form["id"], "response": out["id"]},
                                   container=self.org["id"])["status"], "paid")
        self.assertEqual(self.response(out["id"])["answers"]["fee"]["status"], "paid")
        stats = self.as_boss("form.insights", {"id": self.form["id"]})
        fee = next(q for q in stats["questions"] if q["id"] == "fee")
        self.assertEqual((fee["paid"], fee["total_paid"], fee["currency"]), (1, "5000", "TZS"))

    def test_a_payment_that_fails_at_once_marks_the_answer(self):
        self.till.answer = "failed"
        out = self.answer()
        self.assertEqual(out["payment"]["status"], "failed")
        self.assertEqual(self.response(out["id"])["payment_status"], "failed")

    def test_a_changed_answer_keeps_its_payment_and_a_failed_one_is_paid_again(self):
        self.as_boss("form.form.update", {"id": self.form["id"], "audience": "signed_in", "one_per_person": True,
                                          "editable": True})
        _p, token = self.person("Juma")

        def send(answers):
            return self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"],
                                                  "answers": answers}, token=token, container=self.org["id"])

        self.till.answer = "sent"
        first = send({"name": "Juma", "fee": {"account": "0754000111"}})
        changed = send({"name": "Juma B", "fee": {"amount": "5000", "currency": "TZS", "status": "waiting"}})
        self.assertEqual((changed["id"], len(self.till.charges)), (first["id"], 1))
        self.assertEqual(changed["payment"], {"status": "waiting", "next_url": ""})
        self.assertEqual(self.response(first["id"])["answers"]["fee"]["status"], "waiting")
        self.as_boss("form.form.update", {"id": self.form["id"], "editable": False})
        with self.assertRaises(Conflict):
            send({"name": "Juma C", "fee": {"account": "0754000111"}})
        self.till.answer = "failed"
        _q, other = self.person("Neema")
        failed = self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"], "answers": {
            "name": "Neema", "fee": {"account": "0754000222"}}}, token=other, container=self.org["id"])
        self.assertEqual(failed["payment"]["status"], "failed")
        self.till.answer = "succeeded"
        again = self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"], "answers": {
            "name": "Neema", "fee": {"account": "0754000222"}}}, token=other, container=self.org["id"])
        self.assertEqual((again["id"], again["payment"]["status"]), (failed["id"], "paid"))

    def test_without_a_provider_nothing_is_kept(self):
        with registry.use("payments.provider"):
            with self.assertRaises(Conflict):
                self.answer()
        self.assertEqual(self.as_boss("form.response.list", {"id": self.form["id"]})["items"], [])

    def _payment(self, response_id):
        from siliconie.form.infrastructure.models import Response

        with system_context(UUID(self.org["id"])):
            return Response.objects.get(id=response_id).payment_id
