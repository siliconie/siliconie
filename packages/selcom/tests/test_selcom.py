import base64
import hashlib
import hmac
import json
from contextlib import ExitStack
from decimal import Decimal
from unittest import mock
from uuid import UUID
from urllib.parse import parse_qs, urlsplit

from siliconie.kernel import Conflict, Forbidden, Incoming, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.models import Payment
from siliconie.selcom.domain import rules
from siliconie.selcom.infrastructure import client
from siliconie.selcom.infrastructure.provider import Selcom
from support import PaymentsTestCase


class FakeSelcom:
    """Selcom's gateway, as its API reference describes it; it checks every signature."""

    def __init__(self):
        self.calls, self.state, self.amount = [], "PENDING", "15000"
        self.order = {"resultcode": "000", "result": "SUCCESS", "message": "Order created"}
        self.cash_in = {"resultcode": "111", "message": "In progress"}

    def __call__(self, method, url, body=None, headers=None):
        parts, headers = urlsplit(url), headers or {}
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        signed = body if body is not None else query
        text = f"timestamp={headers['Timestamp']}" + "".join(
            f"&{f}={signed.get(f, '')}" for f in headers["Signed-Fields"].split(","))
        digest = base64.b64encode(hmac.new(b"s3cret", text.encode(), hashlib.sha256).digest()).decode()
        self.calls.append((method, parts.path, body, dict(headers), query))
        if headers["Digest"] != digest or headers["Authorization"] != "SELCOM " + base64.b64encode(b"key-1").decode():
            return 403, {"resultcode": "403", "message": "Invalid signature"}
        if parts.path in (rules.ORDER_PATH, rules.MINIMAL_ORDER_PATH):
            return 200, self.order
        if parts.path == rules.PUSH_PATH:
            return 200, {"resultcode": "111", "result": "PENDING", "message": "Request in progress"}
        if parts.path == rules.STATUS_PATH:
            return 200, {"resultcode": "000", "data": [{"order_id": query["order_id"], "payment_status": self.state,
                                                         "amount": self.amount}]}
        if parts.path == rules.CASH_IN_PATH:
            return 200, {"resultcode": "111", "message": "In progress"}
        if parts.path == rules.CASH_IN_STATUS_PATH:
            return 200, self.cash_in
        return 404, {}


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", Selcom()))
        self.selcom = FakeSelcom()
        stack.enter_context(mock.patch.object(client, "request", self.selcom))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def set_up(self, **more):
        for key, value in {"selcom.vendor": "TILL1", **more}.items():
            self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])
        for name, value in (("selcom/api_key", "key-1"), ("selcom/api_secret", "s3cret")):
            self.as_system("kernel.secrets.set", {"name": name, "value": value}, container=self.org["id"])

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def callback(self, body, query=None):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                status = Callbacks().receive(ctx, Incoming("payments.selcom", json.dumps(body).encode(), {},
                                                           query or {}))
        self.settle()
        return status


class Charges(Base):
    def test_it_is_ready_only_with_its_vendor_key_and_secret(self):
        with system_context(self.org["id"]) as ctx:
            self.assertFalse(Selcom().ready(ctx))
        self.set_up()
        with system_context(self.org["id"]) as ctx:
            self.assertTrue(Selcom().ready(ctx))

    def test_a_charge_is_a_signed_order_and_push_and_a_callback_only_makes_payments_ask(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0754 000 111",
                                                   "description": "Bread"})
        self.assertEqual((p["status"], p["provider"]), ("sent", "selcom"))
        order, push = self.selcom.calls
        ours = p["id"].replace("-", "")
        self.assertEqual(order[1], rules.MINIMAL_ORDER_PATH)
        self.assertEqual((order[2]["order_id"], order[2]["buyer_phone"], order[2]["amount"], order[2]["vendor"]),
                         ("mc" + ours, "255754000111", 15000, "TILL1"))
        self.assertEqual(order[3]["Signed-Fields"], ",".join(order[2]))  # every field sent is signed
        self.assertEqual(push[2], {"transid": "mc" + ours, "order_id": "mc" + ours, "msisdn": "255754000111"})
        self.assertNotIn("s3cret", json.dumps([c[3] for c in self.selcom.calls]))

        self.callback({"order_id": "mc" + ours, "payment_status": "COMPLETED", "resultcode": "000"})
        self.assertEqual(Payment.objects.get().status, "sent")  # Selcom still says pending: not believed
        self.selcom.state = "COMPLETED"
        self.callback({"order_id": "mc" + ours, "payment_status": "COMPLETED"})
        self.assertEqual(Payment.objects.get().status, "succeeded")

    def test_a_paid_order_for_another_amount_is_not_believed(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0754000111"})
        self.selcom.state, self.selcom.amount = "COMPLETED", "100"
        with self.assertLogs("siliconie.selcom", "ERROR"):
            self.callback({"order_id": "mc" + p["id"].replace("-", ""), "payment_status": "COMPLETED"})
        self.assertEqual(Payment.objects.get().status, "sent")

    def test_a_refused_order_or_number_is_declined_and_a_token_guards_callbacks(self):
        self.set_up()
        self.as_system("kernel.secrets.set", {"name": "selcom/callback_token", "value": "t0ken"})
        bad = self.manage("payments.place.collect", {"amount": "100", "account": "0812345678"})
        self.assertEqual((bad["status"], bad["detail"]), ("failed", "This is not a Tanzanian mobile number."))
        self.selcom.order = {"resultcode": "400", "message": "Duplicate order"}
        refused = self.manage("payments.place.collect", {"amount": "100", "account": "0754000111"})
        self.assertEqual((refused["status"], refused["detail"]), ("failed", "Duplicate order"))
        with self.assertRaises(Forbidden):
            self.callback({"order_id": "mc" + refused["id"].replace("-", "")}, {"token": "guess"})


class Cards(Base):
    PAYER = {"name": "Asha Juma", "phone": "0754000111", "address": "Plot 12, Samora Ave", "city": "Dar es Salaam"}

    def card(self, **more):
        return self.manage("payments.place.collect", {"amount": "50000", "method": "card",
                                                      "account": "asha@example.com", "payer": self.PAYER,
                                                      "return_url": "https://shop.example/done", **more})

    def test_cards_wait_for_the_setting_and_send_the_payer_to_selcoms_page(self):
        self.set_up()
        with self.assertRaises(Conflict):  # no provider takes cards here yet
            self.card()
        self.set_up(**{"selcom.cards": True})
        page = "https://checkout.selcom.example/pay/abc"
        self.selcom.order = {"resultcode": "000", "data": [{"payment_gateway_url": base64.b64encode(
            page.encode()).decode(), "payment_token": "80000001"}]}
        p = self.card()
        self.assertEqual((p["status"], p["provider"], p["next_url"]), ("sent", "selcom", page))
        (order,) = [c for c in self.selcom.calls if c[1] == rules.ORDER_PATH]
        body = order[2]
        self.assertEqual((body["payment_methods"], body["buyer_email"], body["buyer_phone"], body["amount"]),
                         ("CARD", "asha@example.com", "255754000111", 50000))
        self.assertEqual(body["billing"], {"firstname": "Asha", "lastname": "Juma", "address_1": "Plot 12, Samora Ave",
                                           "city": "Dar es Salaam", "state_or_region": "Dar es Salaam",
                                           "postcode_or_pobox": "00000", "country": "TZ",
                                           "phone": "255754000111"})
        self.assertEqual(base64.b64decode(body["redirect_url"]).decode(), "https://shop.example/done")
        self.assertFalse(any(c[1] == rules.PUSH_PATH for c in self.selcom.calls))  # no push to a phone

        self.selcom.state, self.selcom.amount = "COMPLETED", "50000"
        self.callback({"order_id": "mc" + p["id"].replace("-", ""), "payment_status": "COMPLETED"})
        self.assertEqual(Payment.objects.get(id=p["id"]).status, "succeeded")

    def test_a_card_without_billing_details_or_a_page_is_declined(self):
        self.set_up(**{"selcom.cards": True})
        missing = self.card(payer={"name": "Asha"})
        self.assertEqual((missing["status"], missing["detail"]),
                         ("failed", "Selcom needs the payer's phone, address, city to take a card."))
        self.selcom.order = {"resultcode": "000", "data": [{"payment_gateway_url": "not a page"}]}
        self.assertEqual(self.card()["detail"], "Selcom gave no page to pay the card on.")


class Payouts(Base):
    def test_payouts_wait_for_the_setting_and_the_pin_and_go_as_a_wallet_cash_in(self):
        self.set_up()
        off = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual((off["status"], off["detail"]), ("failed", "not_set_up"))
        self.set_up(**{"selcom.payouts": True})
        no_pin = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual(no_pin["detail"], "not_set_up")
        self.as_system("kernel.secrets.set", {"name": "selcom/vendor_pin", "value": "4321"}, container=self.org["id"])
        p = self.manage("payments.place.pay_out", {"amount": "2500", "account": "0682000111"})
        sent = self.selcom.calls[-1]
        ref = "po" + p["id"].replace("-", "")
        self.assertEqual((sent[1], sent[2]["utilitycode"], sent[2]["utilityref"], sent[2]["amount"],
                          sent[2]["transid"], sent[2]["pin"]),
                         (rules.CASH_IN_PATH, "AMCASHIN", "255682000111", 2500, ref, "4321"))
        self.assertEqual(sent[3]["Signed-Fields"], "transid,utilitycode,utilityref,amount,vendor,pin")
        self.assertEqual(p["status"], "sent")

        from siliconie.payments.application import payments
        with system_context(self.org["id"]) as ctx:
            payments.check(ctx, UUID(p["id"]))  # still in progress
        self.assertEqual(Payment.objects.get(id=p["id"]).status, "sent")
        self.selcom.cash_in = {"resultcode": "000", "result": "SUCCESS", "data": [{"payment_status": "COMPLETED"}]}
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                payments.check(ctx, UUID(p["id"]))
        self.settle()
        self.assertEqual(Payment.objects.get(id=p["id"]).status, "succeeded")
        self.assertEqual(self.selcom.calls[-1][4], {"transid": ref})

    def test_a_payout_to_a_network_without_a_code_is_declined(self):
        self.set_up(**{"selcom.payouts": True, "selcom.cash_in_codes": "Mpesa=VMCASHIN"})
        self.as_system("kernel.secrets.set", {"name": "selcom/vendor_pin", "value": "4321"}, container=self.org["id"])
        p = self.manage("payments.place.pay_out", {"amount": "100", "account": "0682000111"})
        self.assertEqual((p["status"], p["detail"]), ("failed", "Say which mobile network the number is on."))
        ok = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual((ok["status"], self.selcom.calls[-1][2]["utilitycode"]), ("sent", "VMCASHIN"))


class Rules(PaymentsTestCase):
    def test_numbers_ids_and_answers(self):
        self.assertEqual(rules.phone("+255 712 345 678"), "255712345678")
        self.assertEqual(rules.phone("712345678"), "255712345678")
        with self.assertRaises(rules.BadNumber):
            rules.phone("0812345678")
        ours = "ab" * 16
        self.assertEqual(rules.our_id(rules.order_id(ours, payout=True)), ours)
        self.assertEqual(rules.our_id("mc_" + ours), ours)
        self.assertEqual(rules.our_id("something else"), "")
        self.assertEqual(rules.amount(Decimal("2000.60")), 2001)
        self.assertIsNone(rules.status_of({"resultcode": "111"}))
        self.assertFalse(rules.status_of({"resultcode": "000", "data": [{"payment_status": "USERCANCELLED"}]}))
        self.assertEqual(rules.network_of("", "255712345678"), "Tigo")
        self.assertEqual(rules.network_of("Vodacom", "255612345678"), "Mpesa")
        self.assertEqual(dict(rules.cash_in_codes(" airtel = amx ,nonsense")), {"Airtel": "AMX"})
        self.assertIsNone(rules.cash_in_status({"resultcode": "999", "result": "FAIL"}))


class Layers(LayerTests):
    package = "siliconie.selcom"
