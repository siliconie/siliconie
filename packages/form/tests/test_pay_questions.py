from siliconie.kernel import Invalid

from siliconie.form.domain import questions
from siliconie.form.domain.errors import Rejected

from support import FormTestCase

PAY = {"id": "fee", "type": "pay", "label": "Fee", "required": True,
       "config": {"amount": "5000", "currency": "tzs", "methods": ["mobile_money", "card"]}}


def draft(*extra):
    return [], [{"id": "name", "type": "short_text", "label": "Name"}, *extra]


class Questions(FormTestCase):
    def test_a_pay_question_is_a_fixed_or_open_amount_once_per_form(self):
        _sections, kept = questions.clean_draft(*draft(PAY))
        self.assertEqual(kept[1]["config"], {"amount": "5000", "min": None, "max": None, "currency": "TZS",
                                             "methods": ["mobile_money", "card"]})
        with self.assertRaises(Rejected) as caught:
            questions.clean_draft(*draft(PAY, {**PAY, "id": "again"}))
        self.assertEqual(caught.exception.fields, {"questions.again": "pay_once"})
        for config, code in (({"amount": "-1"}, "pay_amount_invalid"), ({"amount": "1.234"}, "pay_amount_invalid"),
                             ({"min": "10", "max": "5"}, "min_above_max"), ({"currency": "shilingi"},
                                                                             "pay_currency_invalid"),
                             ({"methods": ["cash"]}, "pay_methods_invalid")):
            with self.assertRaises(Rejected) as caught:
                questions.clean_draft(*draft({**PAY, "config": config}))
            self.assertEqual(caught.exception.fields, {"questions.fee": code})

    def test_a_payment_answer_names_how_to_pay(self):
        fixed = questions.Question.from_dict({**PAY, "config": questions.clean_config("pay", PAY["config"])})
        kept = questions.check_answers([fixed], {"fee": {"account": "+255 754 000 111", "amount": "1"}})
        self.assertEqual(kept["fee"], {"amount": "5000", "currency": "TZS", "method": "mobile_money",
                                       "account": "+255754000111", "network": "", "payer": {}, "message": ""})
        open_ = questions.Question.from_dict({**PAY, "config": questions.clean_config(
            "pay", {"min": "1000", "max": "9000"})})
        for given, code in (({"account": "0754000111"}, "answer_amount_expected"),
                            ({"account": "0754000111", "amount": "500"}, "answer_too_small"),
                            ({"account": "nope", "amount": "2000"}, "answer_phone_expected"),
                            ({"account": "0754000111", "amount": "2000", "method": "card"},
                             "answer_pay_method_not_offered")):
            with self.assertRaises(Rejected) as caught:
                questions.check_answers([open_], {"fee": given})
            self.assertEqual(caught.exception.fields, {"answers.fee": code})
        card = questions.check_answers([fixed], {"fee": {"method": "card", "account": "a@example.com",
                                                         "payer": {"name": "Asha", "pin": "1234"}}})
        self.assertEqual((card["fee"]["method"], card["fee"]["payer"]), ("card", {"name": "Asha"}))
        others = questions.Question.from_dict({**PAY, "config": questions.clean_config(
            "pay", {"amount": "100", "methods": ["pay_for_me"]})})
        asked = questions.check_answers([others], {"fee": {"method": "pay_for_me", "message": " Help   me "}})
        self.assertEqual((asked["fee"]["account"], asked["fee"]["message"]), ("", "Help me"))


class Publishing(FormTestCase):
    def test_without_payments_a_pay_question_cannot_be_published(self):
        boss, token, org = self.owner()
        form = self.call("form.form.create", {"title": "Fees"}, token=token, container=org["id"])
        sections, rows = draft(PAY)
        self.call("form.form.save", {"id": form["id"], "revision": 0, "sections": sections, "questions": rows},
                  token=token, container=org["id"])
        with self.assertRaises(Invalid) as caught:
            self.call("form.form.publish", {"id": form["id"]}, token=token, container=org["id"])
        self.assertEqual(caught.exception.fields, {"questions.fee": "pay_unavailable"})
