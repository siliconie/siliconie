from siliconie.kernel import Conflict, Invalid, Unauthenticated

from test_paylink import Base

QUESTION = {"id": "school", "type": "short_text", "label": "School", "required": True}
FEE = {"id": "fee", "type": "pay", "label": "Fee", "required": True, "config": {"amount": "5000"}}


class LinkOptions(Base):
    """A link may make its payers sign in, and ask them to answer a form of its place before paying."""

    def as_boss(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"])

    def form(self, questions=(QUESTION,), audience="public", publish=True):
        made = self.as_boss("form.form.create", {"title": "Payer details"})
        self.as_boss("form.form.save", {"id": made["id"], "revision": 0, "sections": [],
                                       "questions": list(questions)})
        self.as_boss("form.form.update", {"id": made["id"], "audience": audience})
        return self.as_boss("form.form.publish", {"id": made["id"]}) if publish else made

    def answer(self, form, token=None):
        return self.call("form.fill.submit", {"id": form["id"], "version": form["version"],
                                              "answers": {"school": "Mlimani"}},
                         token=token, container=self.org["id"])

    def test_a_link_that_signs_in_refuses_anonymous_payers_and_keeps_who_paid(self):
        link = self.manage("paylink.link.create", {"title": "Dues", "amount": "1000", "sign_in": True})
        self.assertTrue(link["sign_in"])
        self.assertTrue(self.anyone("paylink.public.show", {"slug": link["slug"]})["sign_in"])
        with self.assertRaises(Unauthenticated) as caught:
            self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111"})
        self.assertEqual(caught.exception.code, "sign_in_to_pay")
        asha, token = self.person("Asha")
        self.call("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111"}, token=token)
        row = self.manage("paylink.payment.list", {"link": link["id"]})["items"][0]
        self.assertEqual((row["status"], str(row["payer"])), ("succeeded", str(asha.id)))

    def test_payers_answer_the_links_form_first_and_each_answer_pays_once(self):
        form = self.form()
        link = self.manage("paylink.link.create", {"title": "Fees", "amount": "1000", "form": form["id"]})
        page = self.anyone("paylink.public.show", {"slug": link["slug"]})
        self.assertEqual((str(page["form"]["id"]), str(page["form"]["container"])), (form["id"], self.org["id"]))
        pay = {"slug": link["slug"], "phone": "0754000111"}
        with self.assertRaises(Conflict) as caught:
            self.anyone("paylink.public.pay", pay)
        self.assertEqual(caught.exception.code, "payer_details_expected")
        answer = self.answer(form)
        self.anyone("paylink.public.pay", {**pay, "details": answer["id"]})
        row = self.manage("paylink.payment.list", {"link": link["id"]})["items"][0]
        self.assertEqual(str(row["details"]), answer["id"])
        with self.assertRaises(Conflict) as caught:
            self.anyone("paylink.public.pay", {**pay, "details": answer["id"]})
        self.assertEqual(caught.exception.code, "payer_details_used")
        with self.assertRaises(Conflict) as caught:
            self.anyone("paylink.public.pay", {**pay, "details": link["id"]})  # not an answer to the form
        self.assertEqual(caught.exception.code, "payer_details_not_found")

    def test_a_signed_in_payer_pays_only_with_their_own_answer(self):
        form = self.form(audience="signed_in")
        link = self.manage("paylink.link.create", {"title": "Fees", "amount": "1000", "sign_in": True,
                                                   "form": form["id"]})
        _, asha = self.person("Asha")
        _, juma = self.person("Juma")
        answer = self.answer(form, token=asha)
        with self.assertRaises(Conflict) as caught:
            self.call("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111", "details": answer["id"]},
                      token=juma)
        self.assertEqual(caught.exception.code, "payer_details_not_found")
        paid = self.call("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111",
                                                "details": answer["id"]}, token=asha)
        self.assertEqual(paid["status"], "succeeded")

    def test_only_a_fitting_form_may_be_attached(self):
        def refused(data):
            with self.assertRaises(Invalid) as caught:
                self.manage("paylink.link.create", {"title": "Fees", "amount": "1000", **data})
            return caught.exception.fields["form"]

        self.assertEqual(refused({"form": self.org["id"]}), "payer_form_missing")
        self.assertEqual(refused({"form": self.form(publish=False)["id"]}), "payer_form_not_taking")
        self.assertEqual(refused({"form": self.form(questions=(QUESTION, FEE))["id"]}), "payer_form_asks_payment")
        signed_in = self.form(audience="signed_in")
        self.assertEqual(refused({"form": signed_in["id"]}), "payer_form_needs_sign_in")
        link = self.manage("paylink.link.create", {"title": "Fees", "amount": "1000", "sign_in": True,
                                                   "form": signed_in["id"]})
        with self.assertRaises(Invalid):  # signing out would leave the form's people unable to answer
            self.manage("paylink.link.update", {"id": link["id"], "sign_in": False})
        cleared = self.manage("paylink.link.update", {"id": link["id"], "sign_in": False, "clear": ["form"]})
        self.assertEqual((cleared["sign_in"], cleared["form"]), (False, None))
