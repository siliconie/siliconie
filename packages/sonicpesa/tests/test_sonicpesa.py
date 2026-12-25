import json
from contextlib import ExitStack
from unittest import mock

from siliconie.kernel import Incoming, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.models import Payment
from siliconie.sonicpesa.infrastructure import client
from siliconie.sonicpesa.infrastructure.provider import SonicPesa
from support import PaymentsTestCase


class Layers(LayerTests):
    package = "siliconie.sonicpesa"


class FakeSonicPesa:
    """SonicPesa's gateway API: it checks the key and business, and keeps each transaction by its reference."""

    def __init__(self):
        self.calls, self.status, self.refuse = [], "sent", None
        self.amounts = {}

    def __call__(self, url, body, headers):
        operation = url.rsplit("/", 1)[1]
        self.calls.append((operation, body, dict(headers)))
        if headers.get("Authorization") != "Key sk_test_1" or headers.get("Siliconie-Container") != "biz-1":
            return 401, {"error": {"code": "unauthenticated", "message": "Sign in"}}
        if self.refuse:
            return 422, {"error": {"code": "invalid", "message": self.refuse}}
        if operation == "gateway.payment.check":
            ref = body["reference"]
            return 200, {"data": {"reference": ref, "status": self.status, "amount": self.amounts.get(ref)}}
        self.amounts[body["reference"]] = body.get("amount")
        page = "https://sonicpesa.com/checkout/abc" if body.get("method") == "card" else ""
        return 200, {"data": {"reference": body["reference"], "status": "sent", "amount": body.get("amount"),
                              "next_url": page}}


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", SonicPesa()))
        self.api = FakeSonicPesa()
        stack.enter_context(mock.patch.object(client, "request", self.api))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def set_up(self):
        self.as_system("kernel.settings.set", {"key": "sonicpesa.business", "value": "biz-1"},
                       container=self.org["id"])
        self.as_system("kernel.secrets.set", {"name": "sonicpesa/api_key", "value": "sk_test_1"},
                       container=self.org["id"])

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def callback(self, body):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                Callbacks().receive(ctx, Incoming("payments.sonicpesa", json.dumps(body).encode(), {}, {}))
        self.settle()


class Payments(Base):
    def test_ready_only_with_a_business_and_key(self):
        with system_context(self.org["id"]) as ctx:
            self.assertFalse(SonicPesa().ready(ctx))
        self.set_up()
        with system_context(self.org["id"]) as ctx:
            self.assertTrue(SonicPesa().ready(ctx))

    def test_a_charge_goes_to_sonicpesa_and_a_callback_only_makes_payments_ask(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0754000111",
                                                   "description": "Bread"})
        self.assertEqual((p["status"], p["provider"]), ("sent", "sonicpesa"))
        operation, body, headers = self.api.calls[0]
        ours = p["id"].replace("-", "")
        self.assertEqual((operation, body["reference"], body["amount"], body["phone"]),
                         ("gateway.payment.collect", ours, "15000.00", "0754000111"))
        self.assertEqual(headers["Idempotency-Key"], f"gateway.payment.collect:{ours}")
        hook = {"event": "payment.succeeded", "transaction": {"reference": ours, "status": "succeeded"}}
        self.callback(hook)
        self.assertEqual(Payment.objects.get().status, "sent")  # SonicPesa still says sent: not believed
        self.api.status = "succeeded"
        self.callback(hook)
        self.assertEqual(Payment.objects.get().status, "succeeded")

    def test_payouts_and_refusals(self):
        self.set_up()
        out = self.manage("payments.place.pay_out", {"amount": "4000", "account": "0754000111"})
        self.assertEqual((out["status"], out["provider"]), ("sent", "sonicpesa"))
        self.assertEqual(self.api.calls[-1][0], "gateway.payment.pay_out")
        self.api.refuse = "The amount is too small."
        bad = self.manage("payments.place.collect", {"amount": "100", "account": "0754000111"})
        self.assertEqual((bad["status"], bad["detail"]), ("failed", "The amount is too small."))
        self.assertNotIn("sk_test_1", json.dumps([c[1] for c in self.api.calls]))

    def test_a_refund_names_the_payment_it_gives_back(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0754000111"})
        ours = p["id"].replace("-", "")
        self.api.status = "succeeded"
        self.callback({"event": "payment.succeeded", "transaction": {"reference": ours}})
        back = self.manage("payments.place.refund", {"id": p["id"], "amount": "5000"})
        self.assertEqual((back["provider"], back["amount"]), ("sonicpesa", "5000.00"))
        operation, body, _ = self.api.calls[-1]
        self.assertEqual((operation, body["payment"], body["amount"]), ("gateway.payment.refund", ours, "5000.00"))


class Cards(Base):
    def test_a_card_goes_to_sonicpesas_checkout_page(self):
        from siliconie.payments.interface import api as payments

        self.set_up()
        with system_context(self.org["id"]) as ctx:
            p = payments.collect(ctx, "30000", "Juma@Example.com", purpose="test.cards", method="card",
                                 payer={"name": "Juma K", "city": "Mwanza"}, return_url="https://shop.example/back")
        self.assertEqual((p["status"], p["provider"], p["next_url"]),
                         ("sent", "sonicpesa", "https://sonicpesa.com/checkout/abc"))
        operation, body, _ = self.api.calls[-1]
        self.assertEqual((operation, body["method"], body["email"], body["return_url"], body["payer"]["name"]),
                         ("gateway.payment.collect", "card", "juma@example.com", "https://shop.example/back",
                          "Juma K"))
        self.assertNotIn("phone", body)
