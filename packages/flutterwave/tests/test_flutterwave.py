import base64
import hashlib
import hmac
import json
from contextlib import ExitStack
from decimal import Decimal
from unittest import mock
from urllib.parse import urlsplit

from siliconie.kernel import Conflict, Forbidden, Incoming, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.flutterwave.domain import rules
from siliconie.flutterwave.infrastructure import client
from siliconie.flutterwave.infrastructure.provider import Flutterwave
from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.models import Payment
from support import PaymentsTestCase


def sign(body, secret="hash-1"):
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


class FakeFlutterwave:
    """Flutterwave's v4 sandbox, as its reference describes it."""

    def __init__(self):
        self.calls, self.tokens, self.state = [], 0, "pending"
        self.verified = {}
        self.charge_answer = None

    def __call__(self, method, url, body=None, headers=None, form=False):
        parts, headers = urlsplit(url), headers or {}
        self.calls.append((method, parts.path, body, dict(headers)))
        if parts.netloc == "api.flutterwave.com":  # the hosted checkout, on the v3 API
            if headers.get("Authorization") != "Bearer FLWSECK-test":
                return 401, {"status": "error", "message": "Invalid authorization key"}
            if method == "POST" and parts.path == rules.CHECKOUT_PATH:
                return 200, {"status": "success", "message": "Hosted Link",
                             "data": {"link": "https://checkout.flutterwave.com/v3/hosted/pay/flwlnk-1"}}
            if method == "GET" and parts.path == "/v3/transactions/4242/verify":
                return 200, {"status": "success", "data": {"id": 4242, **self.verified}}
            return 404, {"status": "error"}
        if parts.netloc == "idp.flutterwave.com":
            if body["client_secret"] != "very-secret":
                return 401, {"error": "invalid_client"}
            self.tokens += 1
            return 200, {"access_token": f"tok-{self.tokens}", "expires_in": 600}
        if headers.get("Authorization") != f"Bearer tok-{self.tokens}":
            return 401, {"status": "failed", "error": {"message": "Unauthorized"}}
        if method == "POST" and parts.path == rules.CUSTOMERS:
            return 201, {"status": "success", "data": {"id": "cus_1"}}
        if method == "POST" and parts.path == rules.METHODS:
            return 201, {"status": "success", "data": {"id": "pmd_1", "type": "mobile_money"}}
        if method == "POST" and parts.path == rules.CHARGES:
            return self.charge_answer or (201, {"status": "success", "data": {"id": "chg_1", "status": "pending"}})
        if method == "POST" and parts.path == rules.TRANSFERS:
            return 201, {"status": "success", "data": {"id": "trf_1", "status": "NEW"}}
        if method == "GET":
            return 200, {"status": "success", "data": {"id": parts.path.rsplit("/", 1)[1], "status": self.state}}
        return 404, {}


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", Flutterwave()))
        self.flw = FakeFlutterwave()
        stack.enter_context(mock.patch.object(client, "request", self.flw))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def set_up(self, **more):
        for key, value in {"flutterwave.client_id": "client-1", **more}.items():
            self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])
        self.as_system("kernel.secrets.set", {"name": "flutterwave/client_secret", "value": "very-secret"},
                       container=self.org["id"])
        self.as_system("kernel.secrets.set", {"name": "flutterwave/webhook_secret", "value": "hash-1"})

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def webhook(self, data, signature=None):
        raw = json.dumps({"type": "charge.completed", "data": data}).encode()
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                status = Callbacks().receive(ctx, Incoming("payments.flutterwave", raw,
                                                           {"Flutterwave-Signature": signature or sign(raw)}, {}))
        self.settle()
        return status


class Charges(Base):
    def test_a_charge_is_a_customer_a_method_and_a_charge_and_a_signed_webhook_settles_it(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0754 000 111",
                                                   "description": "Bread"})
        self.assertEqual((p["status"], p["provider"]), ("sent", "flutterwave"))
        token, customer, method, charge = self.flw.calls
        ours = p["id"].replace("-", "")
        self.assertEqual(method[2]["mobile_money"], {"country_code": "255", "network": "VODAFONE",
                                                     "phone_number": "754000111"})
        self.assertEqual((charge[2]["reference"], charge[2]["amount"], charge[2]["currency"],
                          charge[2]["customer_id"], charge[2]["payment_method_id"], charge[3]["X-Idempotency-Key"]),
                         (ours, 15000, "TZS", "cus_1", "pmd_1", ours))
        self.assertNotIn("very-secret", json.dumps([c[3] for c in self.flw.calls]))
        self.assertEqual(Payment.objects.get().provider_ref, "chg_1")

        data = {"id": "chg_1", "status": "succeeded", "meta": {"payment": ours}}
        with self.assertRaises(Forbidden):
            self.webhook(data, signature=sign(b"something else"))
        self.webhook({**data, "status": "pending"})
        self.assertEqual(Payment.objects.get().status, "sent")
        self.webhook(data)
        self.assertEqual(Payment.objects.get().status, "succeeded")
        self.assertEqual(self.flw.tokens, 1)

    def test_other_currencies_wait_for_the_setting_and_refusals_are_declined(self):
        self.set_up()
        self.flw.charge_answer = (400, {"status": "failed", "error": {"message": "Invalid phone number"}})
        refused = self.manage("payments.place.collect", {"amount": "100", "account": "0754000111"})
        self.assertEqual((refused["status"], refused["detail"]), ("failed", "Invalid phone number"))
        unknown = self.manage("payments.place.collect", {"amount": "100", "account": "0799000111"})
        self.assertEqual(unknown["detail"], "Say which mobile network the number is on.")
        self.flw.charge_answer = (502, "Bad gateway")
        unclear = self.manage("payments.place.collect", {"amount": "100", "account": "0754000111"})
        self.assertEqual(unclear["status"], "sent")  # the prompt may have gone out

    def test_a_check_asks_flutterwave_for_the_charge(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "100", "account": "0682000111"})
        self.flw.state = "failed"
        checked = self.manage("payments.place.check", {"id": p["id"]})
        self.assertEqual(checked["status"], "failed")
        self.assertEqual(self.flw.calls[-1][1], "/charges/chg_1")


class Cards(Base):
    def card(self, **more):
        return self.manage("payments.place.collect", {
            "amount": "50000", "method": "card", "account": "asha@example.com",
            "payer": {"name": "Asha Juma", "phone": "+255754000111"}, "return_url": "https://shop.example/done",
            **more})

    def checkout_webhook(self, data, hash_="hash-1"):
        raw = json.dumps({"event": "charge.completed", "data": data}).encode()
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                Callbacks().receive(ctx, Incoming("payments.flutterwave", raw, {"verif-hash": hash_}, {}))
        self.settle()

    def test_cards_go_to_the_hosted_checkout_and_settle_only_once_verified(self):
        self.set_up()
        with self.assertRaises(Conflict):  # cards are off
            self.card()
        self.set_up(**{"flutterwave.cards": True})
        self.as_system("kernel.secrets.set", {"name": "flutterwave/secret_key", "value": "FLWSECK-test"},
                       container=self.org["id"])
        p = self.card()
        ours = p["id"].replace("-", "")
        self.assertEqual((p["status"], p["next_url"]),
                         ("sent", "https://checkout.flutterwave.com/v3/hosted/pay/flwlnk-1"))
        body = self.flw.calls[-1][2]
        self.assertEqual((body["tx_ref"], body["amount"], body["currency"], body["payment_options"],
                          body["redirect_url"], body["customer"]["email"], body["customer"]["phonenumber"]),
                         (ours, 50000, "TZS", "card", "https://shop.example/done", "asha@example.com",
                          "+255754000111"))

        with self.assertRaises(Forbidden):
            self.checkout_webhook({"id": 4242, "tx_ref": ours, "status": "successful"}, hash_="guess")
        self.flw.verified = {"tx_ref": ours, "status": "successful", "amount": 40000, "currency": "TZS"}
        self.checkout_webhook({"id": 4242, "tx_ref": ours, "status": "successful"})
        paid = Payment.objects.get(id=p["id"])
        self.assertEqual((paid.status, paid.provider_ref, paid.detail),
                         ("failed", "4242", "Flutterwave's payment does not match this one."))  # less was paid

        q = self.card()
        ours = q["id"].replace("-", "")
        self.flw.verified = {"tx_ref": ours, "status": "successful", "amount": 50000, "currency": "TZS"}
        self.checkout_webhook({"id": 4242, "tx_ref": ours, "status": "successful"})
        self.assertEqual(Payment.objects.get(id=q["id"]).status, "succeeded")

    def test_a_card_payer_needs_an_email_and_a_payment_without_flutterwaves_id_waits(self):
        self.set_up(**{"flutterwave.cards": True})
        self.as_system("kernel.secrets.set", {"name": "flutterwave/secret_key", "value": "FLWSECK-test"},
                       container=self.org["id"])
        phone_only = self.card(account="0754000111", payer={"name": "Asha"})
        self.assertEqual(phone_only["detail"], "Flutterwave needs the payer's email to take a card.")
        p = self.card()
        self.assertEqual(self.manage("payments.place.check", {"id": p["id"]})["status"], "sent")


class Payouts(Base):
    def test_payouts_wait_for_the_setting_and_go_as_a_direct_transfer(self):
        self.set_up()
        off = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual((off["status"], off["detail"]), ("failed", "not_set_up"))
        self.set_up(**{"flutterwave.payouts": True})
        p = self.manage("payments.place.pay_out", {"amount": "2500", "account": "0682000111", "name": "Juma Ali"})
        sent = self.flw.calls[-1][2]
        recipient = sent["payment_instruction"]["recipient"]
        self.assertEqual((recipient["mobile_money"], recipient["name"], p["status"]),
                         ({"network": "AIRTEL", "country": "TZ", "msisdn": "255682000111"},
                          {"first": "Juma", "last": "Ali"}, "sent"))


class Rules(PaymentsTestCase):
    def test_numbers_networks_and_answers(self):
        self.assertEqual(rules.phone("0712 345 678"), ("255", "712345678"))
        self.assertEqual(rules.phone("+254 712 345 678"), ("254", "712345678"))
        with self.assertRaises(rules.BadNumber):
            rules.phone("712")
        self.assertEqual(rules.network_of("Yas", "255", "712345678"), "TIGO")
        self.assertEqual(rules.network_of("", "255", "622000111"), "HALOPESA")
        self.assertEqual(rules.key("ab-cd"), "abcd00000000")
        self.assertEqual(rules.amount(Decimal("10.50")), 10.5)
        self.assertFalse(rules.state_of({"status": "declined"}))


class Layers(LayerTests):
    package = "siliconie.flutterwave"
