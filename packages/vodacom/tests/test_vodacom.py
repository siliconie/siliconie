import base64
import json
from contextlib import ExitStack
from decimal import Decimal
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from siliconie.kernel import Forbidden, Incoming, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.models import Payment
from siliconie.vodacom.domain import rules
from siliconie.vodacom.infrastructure import client
from siliconie.vodacom.infrastructure.provider import Vodacom
from support import PaymentsTestCase

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                    serialization.PublicFormat.SubjectPublicKeyInfo).decode()
BARE = "".join(PEM.splitlines()[1:-1])  # the portal shows the key without its PEM lines


def plain(bearer):
    return KEY.decrypt(base64.b64decode(bearer), padding.PKCS1v15()).decode()


class FakeMpesa:
    """The OpenAPI sandbox: it decrypts every bearer with Vodacom's private key."""

    def __init__(self):
        self.calls, self.sessions, self.state = [], 0, "Pending"
        self.c2b = {"output_ResponseCode": "INS-0", "output_ResponseDesc": "Request processed successfully",
                    "output_TransactionID": "mp-1", "output_ConversationID": "conv-1"}

    def __call__(self, method, url, body=None, headers=None, timeout=30):
        parts = urlsplit(url)
        path = parts.path.split("/vodacomTZN/")[1]
        bearer = plain(headers["Authorization"].removeprefix("Bearer "))
        self.calls.append((method, parts.path, body, {k: v[0] for k, v in parse_qs(parts.query).items()}, bearer))
        if path == rules.SESSION_PATH:
            if bearer != "api-key-1":
                return 401, {"output_ResponseCode": "INS-2051", "output_ResponseDesc": "Invalid API key"}
            self.sessions += 1
            return 200, {"output_ResponseCode": "INS-0", "output_SessionID": f"session-{self.sessions}"}
        if bearer != f"session-{self.sessions}":
            return 401, {"output_ResponseCode": "INS-993", "output_ResponseDesc": "Session expired"}
        if path == rules.C2B_PATH:
            return 200, self.c2b
        if path == rules.B2C_PATH:
            return 200, {"output_ResponseCode": "INS-0", "output_TransactionID": "mp-out"}
        if path == rules.STATUS_PATH:
            return 200, {"output_ResponseCode": "INS-0", "output_ResponseTransactionStatus": self.state}
        return 404, {}


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", Vodacom()))
        self.mpesa = FakeMpesa()
        stack.enter_context(mock.patch.object(client, "request", self.mpesa))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def set_up(self, **more):
        for key, value in {"vodacom.public_key": BARE, "vodacom.shortcode": "000000", **more}.items():
            self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])
        self.as_system("kernel.secrets.set", {"name": "vodacom/api_key", "value": "api-key-1"},
                       container=self.org["id"])

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def callback(self, body, query=None):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                status = Callbacks().receive(ctx, Incoming("payments.vodacom", json.dumps(body).encode(), {},
                                                           query or {}))
        self.settle()
        return status


class Charges(Base):
    def test_a_charge_is_a_c2b_with_an_encrypted_session_and_settles_by_its_status(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0754 000 111",
                                                   "network": "Vodacom", "description": "Bread"})
        self.assertEqual((p["status"], p["provider"]), ("sent", "vodacom"))
        session, c2b = self.mpesa.calls
        ours = p["id"].replace("-", "")
        self.assertEqual(session[1], "/sandbox/ipg/v2/vodacomTZN/getSession/")
        self.assertEqual((c2b[2]["input_CustomerMSISDN"], c2b[2]["input_Amount"], c2b[2]["input_ServiceProviderCode"],
                          c2b[2]["input_ThirdPartyConversationID"], c2b[2]["input_TransactionReference"]),
                         ("255754000111", "15000", "000000", ours, ours[:20]))
        self.assertEqual(Payment.objects.get().provider_ref, "mp-1")

        self.callback({"input_ThirdPartyConversationID": ours, "input_TransactionID": "mp-1",
                       "input_ResultCode": "INS-0"})
        self.assertEqual(Payment.objects.get().status, "sent")  # M-Pesa still says pending: not believed
        self.assertEqual(self.mpesa.calls[-1][3]["input_QueryReference"], "mp-1")
        self.mpesa.state = "Completed"
        self.callback({"input_ThirdPartyConversationID": ours, "input_ResultCode": "INS-0"})
        self.assertEqual(Payment.objects.get().status, "succeeded")
        self.assertEqual(self.mpesa.sessions, 1)  # the session was kept

    def test_a_refusal_is_declined_and_an_unclear_answer_is_checked_later(self):
        self.set_up()
        self.mpesa.c2b = {"output_ResponseCode": "INS-2006", "output_ResponseDesc": "Insufficient balance"}
        refused = self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        self.assertEqual((refused["status"], refused["detail"]), ("failed", "Insufficient balance"))
        self.mpesa.c2b = {"output_ResponseCode": "INS-9", "output_ResponseDesc": "Request timeout"}
        unclear = self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        self.assertEqual(unclear["status"], "sent")

    def test_a_forgotten_session_is_fetched_again_and_a_token_guards_callbacks(self):
        self.set_up()
        self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        self.mpesa.sessions += 1  # M-Pesa forgot the session we keep
        self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        self.assertEqual(self.mpesa.sessions, 3)
        self.as_system("kernel.secrets.set", {"name": "vodacom/callback_token", "value": "t0ken"})
        with self.assertRaises(Forbidden):
            self.callback({"input_ThirdPartyConversationID": "ab" * 16}, {"token": "guess"})


class Payouts(Base):
    def test_payouts_need_a_b2c_shortcode(self):
        self.set_up()
        off = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual((off["status"], off["detail"]), ("failed", "not_set_up"))
        self.set_up(**{"vodacom.payout_shortcode": "111111"})
        p = self.manage("payments.place.pay_out", {"amount": "2500.50", "account": "0754000111"})
        sent = self.mpesa.calls[-1][2]
        self.assertEqual((sent["input_ServiceProviderCode"], sent["input_Amount"], p["status"]),
                         ("111111", "2500.50", "sent"))


class Rules(PaymentsTestCase):
    def test_numbers_amounts_and_answers(self):
        self.assertEqual(rules.phone("+255 754 000 111"), "255754000111")
        with self.assertRaises(rules.BadNumber):
            rules.phone("0812345678")
        self.assertEqual(rules.amount(Decimal("2000.00")), "2000")
        self.assertIsNone(rules.status_of({"output_ResponseCode": "INS-14"}))
        self.assertFalse(rules.status_of({"output_ResponseCode": "INS-0", "output_ResponseTransactionStatus":
                                          "Completed", "output_Reversed": "true"}))
        self.assertEqual(plain(client.encrypt(PEM, "hi")), "hi")


class Layers(LayerTests):
    package = "siliconie.vodacom"
