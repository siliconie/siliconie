import base64
import json
from contextlib import ExitStack
from decimal import Decimal
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from hashlib import sha512
from uuid import UUID

from siliconie.kernel import Conflict, Forbidden, Incoming, Limited, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.azampay.domain import rules
from siliconie.azampay.infrastructure import client
from siliconie.azampay.infrastructure.provider import AzamPay
from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.models import Payment
from support import PaymentsTestCase

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                    serialization.PublicFormat.SubjectPublicKeyInfo).decode()
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def sign(text, key=KEY):
    return base64.b64encode(key.sign(text.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()


class FakeAzamPay:
    """AzamPay's sandbox, as its API reference describes it."""

    def __init__(self):
        self.calls, self.tokens, self.status = [], 0, {"data": {"status": "processing"}}
        self.checkout = {"success": True, "transactionId": "az-1", "message": "Request in progress"}

    def __call__(self, method, url, body=None, headers=None):
        parts, headers = urlsplit(url), headers or {}
        self.calls.append((method, parts.netloc + parts.path, body, dict(headers or {}), parse_qs(parts.query)))
        if parts.path == rules.TOKEN_PATH:
            if body["clientSecret"] != "very-secret":
                return 423, {"success": False, "message": "Provided detail is not valid for this app"}
            self.tokens += 1
            return 200, {"data": {"accessToken": f"jwt-{self.tokens}", "expire": "2099-01-01T00:00:00Z"},
                         "success": True, "statusCode": 200}
        if parts.path == rules.PUBLIC_KEY_PATH:
            return 200, {"data": PEM}
        if headers.get("Authorization") != f"Bearer jwt-{self.tokens}":
            return 401, {"message": "Please Provide Valid Authorization"}
        if parts.path == rules.CHECKOUT_PATH:
            return 200, self.checkout
        if parts.path == rules.DISBURSE_PATH:
            return 200, {"pgReferenceId": "pg-7", "message": "Your transaction is in process", "success": True,
                         "statusCode": 200}
        if parts.path == rules.STATUS_PATH:
            return 200, self.status
        if parts.path == rules.BANKS_PATH:
            return 200, {"data": [{"bankName": "CRDB", "displayName": "CRDB Bank"}, {"bankName": "NMB"}]}
        if parts.path == rules.LOOKUP_PATH:
            return 200, {"name": "JUMA  ALI", "message": "Success", "status": True}
        if parts.path.startswith(rules.BALANCE_PATH):
            return 200, {"data": {"balance": 250000.5}, "success": True}
        return 404, {}


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        self.provider = AzamPay()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.provider))
        self.azam = FakeAzamPay()
        stack.enter_context(mock.patch.object(client, "request", self.azam))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.manage("container.update", {"visibility": "public"})

    def set_up(self, **more):
        """The bakery's own AzamPay app; what checks callbacks is the platform's."""
        for key, value in {"azampay.app_name": "Bakery", "azampay.client_id": "client-1", **more}.items():
            platform = key in ("azampay.public_key", "azampay.callback_user")
            self.as_system("kernel.settings.set", {"key": key, "value": value},
                           container=None if platform else self.org["id"])
        self.as_system("kernel.secrets.set", {"name": "azampay/client_secret", "value": "very-secret"},
                       container=self.org["id"])

    def manage(self, operation, data):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def callback(self, body, query=None):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                status = Callbacks().receive(ctx, Incoming("payments.azampay", json.dumps(body).encode(), {},
                                                           query or {}))
        self.settle()
        return status


class Setup(Base):
    def test_it_is_ready_only_with_its_app_and_secret(self):
        with system_context(self.root.id) as ctx:
            self.assertFalse(self.provider.ready(ctx))
        self.set_up()
        with system_context(self.org["id"]) as ctx:
            self.assertTrue(self.provider.ready(ctx))


class Charges(Base):
    def test_a_charge_goes_to_azampays_checkout_and_its_signed_callback_settles_it(self):
        self.set_up()
        p = self.manage("payments.place.collect", {"amount": "15000", "account": "0712 345 678",
                                                   "description": "Bread"})
        self.assertEqual((p["status"], p["provider"]), ("sent", "azampay"))
        token_call, checkout = self.azam.calls
        self.assertNotIn("very-secret", json.dumps(checkout[3]))
        self.assertEqual(checkout[1], "sandbox.azampay.co.tz/azampay/mno/checkout")
        ours = p["id"].replace("-", "")
        self.assertEqual(checkout[2], {"accountNumber": "255712345678", "amount": 15000, "currency": "TZS",
                                       "externalId": ours, "provider": "Tigo"})  # 071 is Tigo's
        self.assertEqual(Payment.objects.get().provider_ref, "az-1")

        body = {"utilityref": ours, "externalreference": ours, "transactionstatus": "success",
                "operator": "Tigo", "reference": "az-1", "amount": "15000", "msisdn": "255712345678",
                "message": "Paid", "clientId": "client-1"}
        with self.assertRaises(Forbidden):  # unsigned, and nothing else set to show it is genuine
            self.callback(body)
        with self.assertRaises(Forbidden):  # signed by someone else
            self.callback({**body, "signature": sign(ours + ours, OTHER)})
        self.assertEqual(self.callback({**body, "signature": sign(ours + ours)}), 200)
        self.assertEqual(Payment.objects.get().status, "succeeded")
        self.assertEqual(self.azam.tokens, 1)  # the token was kept

    def test_a_failed_charge_says_why_and_a_refused_one_is_declined(self):
        self.set_up(**{"azampay.public_key": PEM})
        p = self.manage("payments.place.collect", {"amount": "500", "account": "+255 682 000 111"})
        ours = p["id"].replace("-", "")
        self.assertEqual(self.azam.calls[-1][2]["provider"], "Airtel")
        self.callback({"utilityref": ours, "externalreference": "x", "transactionstatus": "failure",
                       "operator": "Airtel", "message": "Insufficient balance", "signature": sign(ours + "x")})
        self.assertEqual((Payment.objects.get().status, Payment.objects.get().detail),
                         ("failed", "Insufficient balance"))
        self.azam.checkout = {"success": False, "message": "Account Number must be valid"}
        refused = self.manage("payments.place.collect", {"amount": "500", "account": "0682000111"})
        self.assertEqual((refused["status"], refused["detail"]), ("failed", "Account Number must be valid"))
        unknown = self.manage("payments.place.collect", {"amount": "500", "account": "0799000111"})
        self.assertEqual(unknown["detail"], "Say which mobile network the number is on.")

    def test_a_callback_token_or_user_and_password_also_show_it_is_genuine(self):
        self.set_up(**{"azampay.callback_user": "azam"})
        self.as_system("kernel.secrets.set", {"name": "azampay/callback_password", "value": "pw"})  # at the root
        self.as_system("kernel.secrets.set", {"name": "azampay/callback_token", "value": "t0ken"})
        p = self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        ours = p["id"].replace("-", "")
        body = {"utilityref": ours, "transactionstatus": "success", "user": "azam", "password": "pw"}
        with self.assertRaises(Forbidden):
            self.callback(body, {"token": "wrong"})
        with self.assertRaises(Forbidden):
            self.callback({**body, "password": "guess"}, {"token": "t0ken"})
        self.callback(body, {"token": "t0ken"})
        self.assertEqual(Payment.objects.get().status, "succeeded")

    def test_an_expired_token_is_fetched_again(self):
        self.set_up()
        self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        self.azam.tokens += 1  # AzamPay forgot the token we keep
        self.manage("payments.place.collect", {"amount": "500", "account": "0754000111"})
        self.assertEqual(self.azam.tokens, 3)
        self.assertEqual(Payment.objects.filter(status="sent").count(), 2)


class Payouts(Base):
    def test_payouts_need_a_source_account_and_refunds_are_paid_back(self):
        self.set_up()
        no_source = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual((no_source["status"], no_source["detail"]), ("failed", "not_set_up"))
        self.set_up(**{"azampay.payout_account": "1234567", "azampay.payout_name": "Bakery Ltd",
                       "azampay.public_key": PEM})
        charge = self.manage("payments.place.collect", {"amount": "15000", "account": "0754000111",
                                                        "network": "Vodacom"})
        ours = charge["id"].replace("-", "")
        self.callback({"utilityref": ours, "externalreference": "r", "transactionstatus": "success",
                       "signature": sign(ours + "r")})
        refund = self.manage("payments.place.refund", {"id": charge["id"], "amount": "5000"})
        sent = self.azam.calls[-1][2]
        self.assertEqual((sent["destination"]["bankName"], sent["destination"]["accountNumber"],
                          sent["transferDetails"]["amount"], sent["source"]["accountNumber"],
                          sent["externalReferenceId"]), ("mpesa", "255754000111", 5000, "1234567",
                                                         refund["id"].replace("-", "")))
        self.assertEqual(Payment.objects.get(id=refund["id"]).provider_ref, "pg-7")

        # a payout's callback is unsigned: it only makes payments ask AzamPay
        self.callback({"pgReferenceId": "pg-7", "initiatorReferenceId": refund["id"].replace("-", ""),
                       "status": "success", "amount": "5000"})
        self.assertEqual(Payment.objects.get(id=refund["id"]).status, "sent")
        self.assertEqual(self.azam.calls[-1][4], {"pgReferenceId": ["pg-7"], "bankName": ["mpesa"]})
        self.azam.status = {"data": {"status": "success"}, "success": True}
        self.callback({"pgReferenceId": "pg-7", "status": "failure"})
        self.assertEqual(Payment.objects.get(id=refund["id"]).status, "succeeded")
        self.assertEqual(Payment.objects.get(id=charge["id"]).refunded, Decimal("5000.00"))


class BankPayouts(Base):
    SOURCE = {"azampay.payout_account": "1234567", "azampay.payout_name": "Bakery Ltd"}

    def bank_payout(self, **more):
        return self.manage("payments.place.pay_out", {"amount": "70000", "account": "0150 1234 5678",
                                                      "method": "bank", "network": "CRDB", "name": "Juma Ali",
                                                      **more})

    def test_a_bank_payout_needs_its_transfer_type_and_goes_to_the_bank_named(self):
        self.set_up(**self.SOURCE)
        self.assertEqual(self.bank_payout()["detail"], "not_set_up")
        self.set_up(**self.SOURCE, **{"azampay.bank_transfer_type": "bank"})
        p = self.bank_payout()
        sent = self.azam.calls[-1][2]
        self.assertEqual(sent["destination"], {"countryCode": "TZ", "fullName": "Juma Ali", "bankName": "CRDB",
                                               "accountNumber": "015012345678", "currency": "TZS"})
        self.assertEqual((sent["transferDetails"]["type"], sent["transferDetails"]["amount"], p["status"]),
                         ("bank", 70000, "sent"))
        self.assertNotIn("checksum", sent)
        unnamed = self.bank_payout(name="")
        self.assertEqual((unnamed["status"], unnamed["detail"]),
                         ("failed", "Say which bank, the account number and the name on the account."))
        mobile = self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.assertEqual(self.azam.calls[-1][2]["transferDetails"]["type"], "internal")
        self.assertEqual(mobile["status"], "sent")

        # the payout's state is asked of the bank it went to
        with system_context(self.org["id"]) as ctx:
            from siliconie.payments.application import payments

            payments.check(ctx, UUID(p["id"]))
        self.assertIn({"pgReferenceId": ["pg-7"], "bankName": ["CRDB"]}, [c[4] for c in self.azam.calls])

    def test_only_payouts_go_to_banks(self):
        self.set_up(**self.SOURCE, **{"azampay.bank_transfer_type": "bank"})
        with self.assertRaises(Conflict):
            self.manage("payments.place.collect", {"amount": "100", "account": "015012345678", "method": "bank",
                                                   "network": "CRDB"})

    def test_a_payout_carries_the_checksum_agreed_with_azampay(self):
        fields = "source.accountNumber,destination.accountNumber,transferDetails.amount,externalReferenceId"
        body_only = "".join(line for line in PEM.splitlines() if "-----" not in line)
        for key in (PEM, body_only):
            self.set_up(**self.SOURCE, **{"azampay.bank_transfer_type": "bank", "azampay.checksum_key": key,
                                          "azampay.checksum_fields": fields, "azampay.checksum_separator": "|"})
            p = self.bank_payout()
            sent = self.azam.calls[-1][2]
            digest = KEY.decrypt(base64.b64decode(sent["checksum"]), padding.PKCS1v15())
            ours = p["id"].replace("-", "")
            self.assertEqual(digest, sha512(f"1234567|015012345678|70000|{ours}".encode()).digest())
        self.set_up(**{"azampay.checksum_fields": "destination.nowhere"})
        self.assertEqual(self.bank_payout()["detail"], "not_set_up")


class Tools(Base):
    def test_a_place_sees_the_banks_looks_up_names_and_sees_its_balance(self):
        with self.assertRaises(Conflict):
            self.manage("azampay.bank.list", {})
        self.set_up()
        banks = self.manage("azampay.bank.list", {})["items"]
        self.assertEqual(banks, [{"code": "CRDB", "name": "CRDB Bank"}, {"code": "NMB", "name": "NMB"}])
        self.manage("azampay.bank.list", {})
        self.assertEqual(sum(1 for c in self.azam.calls if c[1].endswith(rules.BANKS_PATH)), 1)  # kept

        self.assertEqual(self.manage("azampay.account.lookup", {"bank": "CRDB", "account": "0150 1234"})["name"],
                         "JUMA ALI")
        self.assertEqual(self.azam.calls[-1][2], {"bankName": "CRDB", "accountNumber": "01501234"})
        self.manage("azampay.account.lookup", {"bank": "Vodacom", "account": "0754 000 111"})
        self.assertEqual(self.azam.calls[-1][2], {"bankName": "mpesa", "accountNumber": "255754000111"})
        with self.assertRaises(Conflict):
            self.manage("azampay.account.lookup", {"bank": "", "account": "1"})

        self.assertEqual(self.manage("azampay.balance.show", {}), {"bank": "azampesa", "balance": "250000.5"})
        self.assertTrue(self.azam.calls[-1][1].endswith(rules.BALANCE_PATH + "azampesa"))
        with self.assertRaises(Conflict):
            self.manage("azampay.balance.show", {"bank": "../x"})

    def test_managers_see_banks_but_not_the_balance_and_lookups_are_limited(self):
        self.set_up()
        helper, token = self.person("Neema")
        self.call("container.join", token=token, container=self.org["id"])
        self.grant_command(helper, "manager", self.org["id"])
        ask = lambda op, data: self.call(op, data, token=token, container=self.org["id"], audience="manage")
        self.assertEqual(len(ask("azampay.bank.list", {})["items"]), 2)
        with self.assertRaises(Forbidden):
            ask("azampay.balance.show", {})
        with self.assertRaises(Limited):
            for _ in range(31):
                ask("azampay.account.lookup", {"bank": "NMB", "account": "123456"})


class Rules(PaymentsTestCase):
    def test_numbers_networks_and_answers(self):
        self.assertEqual(rules.phone("0712 345 678"), "255712345678")
        self.assertEqual(rules.phone("+255712345678", rules.LOCAL), "0712345678")
        with self.assertRaises(rules.BadNumber):
            rules.phone("12345")
        self.assertEqual(rules.network_of("", "0784000111"), "Airtel")
        self.assertEqual(rules.network_of("M-Pesa", "0712345678"), "Mpesa")
        self.assertEqual(rules.amount(Decimal("2000.00")), 2000)
        self.assertEqual(rules.amount(Decimal("2000.50")), 2000.5)
        self.assertIsNone(rules.status_of({"message": "Your transaction is in process"}))
        self.assertFalse(rules.status_of({"data": {"transactionStatus": "FAILED"}}))
        token, keep = rules.token_of({"data": {"accessToken": "t", "expire": "2099-01-01T00:00:00"}})
        self.assertEqual((token, keep), ("t", 3600))

    def test_the_public_key_is_fetched_and_kept(self):
        azam = FakeAzamPay()
        with mock.patch.object(client, "request", azam):
            self.assertEqual(client.public_key("https://sandbox.azampay.co.tz"), PEM)
            client.public_key("https://sandbox.azampay.co.tz")
        self.assertEqual(len(azam.calls), 1)
        self.assertTrue(client.verify(PEM, sign("ab"), [b"ab"]))
        self.assertFalse(client.verify(PEM, "not base64!", [b"ab"]))


class Layers(LayerTests):
    package = "siliconie.azampay"
