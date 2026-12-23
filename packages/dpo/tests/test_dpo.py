from contextlib import ExitStack

from django.test import SimpleTestCase
from unittest import mock
from uuid import UUID
from xml.etree import ElementTree

from siliconie.kernel import Conflict, Incoming, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.models import Payment
from siliconie.dpo.domain import rules
from siliconie.dpo.infrastructure import client
from siliconie.dpo.infrastructure.provider import Dpo
from support import PaymentsTestCase


class FakeDpo:
    """DPO's API3G, as its v6 reference describes it: XML in, XML out, the company token checked."""

    def __init__(self):
        self.calls, self.result, self.amount, self.currency = [], "900", "15000.00", "TZS"
        self.token_result, self.push_result = "000", "130"

    def __call__(self, url, xml):
        root = ElementTree.fromstring(xml)
        asked = {el.tag: (el.text or "") for el in root.iter() if len(el) == 0}
        self.calls.append((url, asked))
        if asked.get("CompanyToken") != "C0MPANY":
            return 200, b"<API3G><Result>801</Result><ResultExplanation>Bad token</ResultExplanation></API3G>"
        kind = asked.get("Request")
        if kind == "createToken":
            return 200, (f"<API3G><Result>{self.token_result}</Result><ResultExplanation>Created</ResultExplanation>"
                         "<TransToken>TOK-1</TransToken><TransRef>R1</TransRef></API3G>").encode()
        if kind == "chargeTokenMobile":
            return 200, (f"<API3G><Result>{self.push_result}</Result>"
                         "<ResultExplanation>Sent</ResultExplanation></API3G>").encode()
        if kind == "verifyToken":
            return 200, (f"<API3G><Result>{self.result}</Result><ResultExplanation>As it is</ResultExplanation>"
                         f"<TransactionAmount>{self.amount}</TransactionAmount>"
                         f"<TransactionCurrency>{self.currency}</TransactionCurrency></API3G>").encode()
        return 404, b""


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", Dpo()))
        self.dpo = FakeDpo()
        stack.enter_context(mock.patch.object(client, "request", self.dpo))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def set_up(self, **more):
        for key, value in {"dpo.service_type": "5525", **more}.items():
            self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])
        self.as_system("kernel.secrets.set", {"name": "dpo/company_token", "value": "C0MPANY"},
                       container=self.org["id"])

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def notice(self, body, query=None):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                Callbacks().receive(ctx, Incoming("payments.dpo", body, {}, query or {}))
        self.settle()

    def card(self, **more):
        return self.manage("payments.place.collect", {"amount": "15000", "method": "card",
                                                      "account": "asha@example.com", "payer": {"name": "Asha Juma"},
                                                      "return_url": "https://shop.example/done", **more})


class Cards(Base):
    def test_it_is_ready_only_with_its_token_and_service_type(self):
        with system_context(self.org["id"]) as ctx:
            self.assertFalse(Dpo().ready(ctx))
        self.set_up()
        with system_context(self.org["id"]) as ctx:
            self.assertTrue(Dpo().ready(ctx))
            self.assertFalse(Dpo().ready_for(ctx, "mobile_money"))

    def test_a_card_opens_a_token_and_sends_the_payer_to_dpos_page(self):
        self.set_up()
        p = self.card()
        self.assertEqual((p["status"], p["provider"], p["next_url"]),
                         ("sent", "dpo", "https://secure.3gdirectpay.com/payv2.php?ID=TOK-1"))
        (url, asked), = self.dpo.calls
        self.assertEqual(url, rules.LIVE)
        self.assertEqual((asked["Request"], asked["PaymentAmount"], asked["PaymentCurrency"], asked["CompanyRef"],
                          asked["RedirectURL"], asked["ServiceType"], asked["customerEmail"],
                          asked["customerFirstName"], asked["customerLastName"]),
                         ("createToken", "15000.00", "TZS", "sp" + p["id"].replace("-", ""),
                          "https://shop.example/done", "5525", "asha@example.com", "Asha", "Juma"))

    def test_a_notice_is_never_believed_and_verify_settles_it(self):
        self.set_up()
        p = self.card()
        ref = "sp" + p["id"].replace("-", "")
        self.notice(b"", {"TransactionToken": "TOK-1", "CompanyRef": ref})
        self.assertEqual(Payment.objects.get().status, "sent")  # DPO still says not paid
        self.dpo.result = "000"
        self.notice(f"<API3G><TransactionToken>TOK-1</TransactionToken><CompanyRef>{ref}</CompanyRef>"
                    "</API3G>".encode())
        self.assertEqual(Payment.objects.get().status, "succeeded")

    def test_a_declined_payment_fails_and_a_wrong_amount_is_left_for_staff(self):
        self.set_up()
        p = self.card()
        self.dpo.result, self.dpo.amount = "000", "100.00"
        from siliconie.payments.application import payments
        with self.assertLogs("siliconie.dpo", "ERROR"):
            with system_context(self.org["id"]) as ctx:
                payments.check(ctx, UUID(p["id"]))
        self.assertEqual(Payment.objects.get().status, "sent")
        self.dpo.result = "904"
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                payments.check(ctx, UUID(p["id"]))
        self.settle()
        self.assertEqual(Payment.objects.get().status, "failed")

    def test_a_refused_token_or_another_currency_is_not_taken(self):
        self.set_up()
        self.dpo.token_result = "802"
        refused = self.card()
        self.assertEqual(refused["status"], "failed")
        self.set_up(**{"dpo.currencies": "USD"})
        self.assertEqual(self.card()["detail"], "not_set_up")  # DPO does not take TZS here now


class MobileMoney(Base):
    def test_mobile_money_waits_for_the_setting_then_pushes_a_prompt(self):
        self.set_up()
        with self.assertRaises(Conflict):
            self.manage("payments.place.collect", {"amount": "15000", "account": "0754000111", "network": "Vodacom"})
        self.set_up(**{"dpo.mobile": True, "dpo.currencies": "TZS,KES"})
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "+254 712 345 678",
                                                   "network": "Safaricom", "currency": "KES"})
        self.assertEqual((p["status"], p["provider"]), ("sent", "dpo"))
        _, push = self.dpo.calls[-1]
        self.assertEqual((push["Request"], push["TransactionToken"], push["PhoneNumber"], push["MNO"],
                          push["MNOcountry"]), ("chargeTokenMobile", "TOK-1", "254712345678", "Safaricom", "kenya"))

    def test_a_number_without_a_network_or_a_failed_push_is_declined(self):
        self.set_up(**{"dpo.mobile": True})
        self.dpo.push_result = "999"
        failed = self.manage("payments.place.collect", {"amount": "100", "account": "0754000111",
                                                        "network": "Vodacom"})
        self.assertEqual((failed["status"], failed["detail"]), ("failed", "Sent"))


class Layers(LayerTests):
    package = "siliconie.dpo"


class Parts(SimpleTestCase):
    def test_numbers_and_refs(self):
        self.assertEqual(rules.phone("0754 000 111"), ("255754000111", "TZ"))
        self.assertEqual(rules.phone("+256 772 000111"), ("256772000111", "UG"))
        with self.assertRaises(rules.BadNumber):
            rules.phone("12")
        self.assertEqual(rules.our_id(rules.ref_of("a" * 32)), "a" * 32)
        self.assertEqual(rules.our_id("other"), "")
        self.assertIn("&lt;b&gt;", rules.verify_token(rules.Account("t", "1"), "<b>"))
