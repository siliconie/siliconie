from contextlib import ExitStack
from datetime import timedelta
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, registry
from siliconie.paylink.application import pfm as app
from siliconie.paylink.infrastructure.models import Request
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


class OthersPay(PaylinkTestCase):
    """A pay question may let the person answering ask others to pay, through a Pay For Me request."""

    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.as_system("kernel.settings.set", {"key": "paylink.pfm_enabled", "value": True},
                       container=self.org["id"])
        fee = {**QUESTIONS[1], "config": {"amount": "15000", "methods": ["mobile_money", "pay_for_me"]}}
        form = self.as_boss("form.form.create", {"title": "Tuition"})
        self.as_boss("form.form.save", {"id": form["id"], "revision": 0, "sections": [],
                                        "questions": [QUESTIONS[0], fee]})
        self.as_boss("form.form.update", {"id": form["id"], "audience": "signed_in", "one_per_person": True})
        self.form = self.as_boss("form.form.publish", {"id": form["id"]})
        self.p, self.token = self.person("Asha")

    def as_boss(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"])

    def ask(self, token=None):
        return self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"], "answers": {
            "name": "Asha", "fee": {"method": "pay_for_me", "message": "Help me with  fees"}}},
            token=token or self.token, container=self.org["id"])

    def answer_of(self, response_id):
        rows = self.as_boss("form.response.list", {"id": self.form["id"]})["items"]
        return next(r for r in rows if r["id"] == response_id)

    def test_a_place_without_pay_for_me_cannot_offer_it(self):
        self.as_system("kernel.settings.set", {"key": "paylink.pfm_enabled", "value": False},
                       container=self.org["id"])
        copy = self.as_boss("form.form.create", {"title": "Fees"})
        fee = {**QUESTIONS[1], "config": {"amount": "15000", "methods": ["mobile_money", "pay_for_me"]}}
        self.as_boss("form.form.save", {"id": copy["id"], "revision": 0, "sections": [], "questions": [fee]})
        with self.assertRaises(Invalid) as caught:
            self.as_boss("form.form.publish", {"id": copy["id"]})
        self.assertEqual(caught.exception.fields, {"questions.fee": "pay_method_unavailable"})

    def test_others_pay_and_the_answer_is_paid(self):
        out = self.ask()
        self.assertEqual(out["payment"]["status"], "waiting")
        slug = out["payment"]["pay_for_me"]["slug"]
        self.assertEqual(self.till.charges, [])  # nobody was charged for the answer itself
        page = self.call("paylink.pfm.public.show", {"slug": slug})
        self.assertEqual((page["title"], page["target"], page["message"]), ("Tuition", "15000.00", "Help me with fees"))
        for amount in ("10000", "5000"):
            self.call("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000222", "amount": amount})
        kept = self.answer_of(out["id"])
        self.assertEqual((kept["payment_status"], kept["answers"]["fee"]["status"], kept["answers"]["fee"]["request"]),
                         ("paid", "paid", slug))
        mine = self.call("paylink.pfm.show", {"slug": slug}, token=self.token)
        self.assertEqual((mine["state"], mine["answer"], mine["link"]), ("funded", out["id"], None))

    def test_a_request_that_runs_out_fails_the_answer_which_may_be_given_again(self):
        out = self.ask()
        slug = out["payment"]["pay_for_me"]["slug"]
        self.call("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000222", "amount": "5000"})
        Request.objects.filter(slug=slug).update(expires_at=timezone.now() - timedelta(seconds=1))
        row = Request.objects.get(slug=slug)
        self.as_system(app.EXPIRE, {"id": str(row.id)}, container=row.container_id)
        self.assertEqual(self.answer_of(out["id"])["payment_status"], "failed")
        again = self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"], "answers": {
            "name": "Asha", "fee": {"account": "0754000111"}}}, token=self.token, container=self.org["id"])
        self.assertEqual((again["id"], again["payment"]["status"]), (out["id"], "paid"))

    def test_only_someone_signed_in_may_ask_others(self):
        self.as_boss("form.form.update", {"id": self.form["id"], "audience": "public", "one_per_person": False})
        with self.assertRaises(Conflict) as caught:
            self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"], "answers": {
                "name": "Asha", "fee": {"method": "pay_for_me"}}}, container=self.org["id"])
        self.assertEqual(caught.exception.code, "sign_in_to_ask_others")
