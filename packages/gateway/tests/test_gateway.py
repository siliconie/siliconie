import json
from contextlib import ExitStack
from uuid import UUID

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, plugin, registry
from siliconie.kernel.refs import ActorRef
from siliconie.kernel.testing import LayerTests

from siliconie.gateway.application.ports import Sender, Sent
from siliconie.gateway.domain import rules
from siliconie.payments.interface.providers import Provider, Started
from support import GatewayTestCase


@plugin("till")
class Till(Provider):
    label = "Till"
    methods = ("mobile_money",)
    payouts = True

    def __init__(self):
        self.answer = "succeeded"

    def collect(self, ctx, charge):
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer)

    def pay_out(self, ctx, payout):
        return Started(provider_ref=f"t-{payout.id[:8]}", status=self.answer)


@plugin("sandbox")
class Sandbox(Till):
    label = "Sandbox"
    sandbox = True

    def ready(self, ctx):
        return False  # never for real money


@plugin("fake")
class FakeSender(Sender):
    def __init__(self):
        self.posts, self.answers = [], []

    def post(self, url, body, headers, timeout):
        self.posts.append((url, body, headers))
        return self.answers.pop(0) if self.answers else Sent(200)


class Base(GatewayTestCase):
    def setUp(self):
        super().setUp()
        self.till, self.sender = Till(), FakeSender()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        stack.enter_context(registry.use("gateway.sender", self.sender))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.shop = self.client_system("Shop")

    def client_system(self, name, permissions=None, test=False):
        account = self.manage("service.account.create", {"name": name})
        token = f"key-{account['id']}"
        self.tokens.tokens[token] = ActorRef(UUID(str(account["id"])), "service", proof="test")
        self.manage("gateway.client.put", {"service_account": account["id"], "permissions": permissions or [],
                                           "test": test})
        return token

    def api(self, operation, data=None, token=None):
        return self.call(operation, data or {}, token=token or self.shop, container=self.org["id"],
                         audience="gateway")

    def manage(self, operation, data=None):
        return self.call(operation, data or {}, token=self.boss_token, container=self.org["id"], audience="manage")

    def set_callback(self, url="https://shop.example/hooks", secret="s3cret-for-tests"):
        self.as_system("kernel.settings.set", {"key": "gateway.callback_url", "value": url},
                       container=self.org["id"])
        if secret:
            registry.one("kernel.secret_store").put(UUID(str(self.org["id"])),
                                                    "gateway/signing_secret", secret, None)


class Payments(Base):
    def test_a_client_collects_once_per_reference_and_hears_back_signed(self):
        self.set_callback()
        first = self.api("gateway.payment.collect", {"reference": "order-1", "amount": "5000",
                                                     "phone": "0712345678"})
        self.assertEqual((first["reference"], first["status"], first["amount"]), ("order-1", "succeeded",
                                                                                  "5000.00"))
        self.assertNotIn("client", first)
        again = self.api("gateway.payment.collect", {"reference": "order-1", "amount": "5000",
                                                     "phone": "0712345678"})
        self.assertEqual(again["id"], first["id"])
        with self.assertRaises(Conflict):
            self.api("gateway.payment.pay_out", {"reference": "order-1", "amount": "1", "phone": "0712345678"})
        self.assertEqual(len(self.sender.posts), 1)
        url, body, headers = self.sender.posts[0]
        self.assertEqual((url, headers[rules.EVENT_HEADER]), ("https://shop.example/hooks", "payment.succeeded"))
        self.assertTrue(rules.verify("s3cret-for-tests", headers[rules.SIGNATURE_HEADER], body))
        sent = json.loads(body)
        self.assertEqual((sent["event"], sent["transaction"]["reference"], sent["transaction"]["status"]),
                         ("payment.succeeded", "order-1", "succeeded"))
        self.assertEqual(self.manage("gateway.delivery.list")["items"][0]["status"], "delivered")
        with self.assertRaises(Invalid):
            self.api("gateway.payment.collect", {"reference": "bad ref", "amount": "1", "phone": "0712345678"})

    def test_an_owner_makes_the_signing_secret_shown_once(self):
        self.set_callback(secret="")
        self.assertEqual(self.manage("gateway.secret.show"), {"set": False, "updated_at": None})
        made = self.manage("gateway.secret.make")
        self.assertTrue(made["secret"].startswith("whsec_"))
        shown = self.manage("gateway.secret.show")
        self.assertTrue(shown["set"])
        self.assertNotIn("secret", shown)
        self.api("gateway.payment.collect", {"reference": "s-1", "amount": "100", "phone": "0712345678"})
        url, body, headers = self.sender.posts[-1]
        self.assertTrue(rules.verify(made["secret"], headers[rules.SIGNATURE_HEADER], body))
        again = self.manage("gateway.secret.make")["secret"]
        self.assertNotEqual(again, made["secret"])

    def test_refunds_payouts_and_failures(self):
        self.set_callback()
        self.api("gateway.payment.collect", {"reference": "o-2", "amount": "8000", "phone": "0712345678"})
        back = self.api("gateway.payment.refund", {"reference": "r-2", "payment": "o-2", "amount": "3000"})
        self.assertEqual((back["kind"], back["status"], back["amount"]), ("refund", "succeeded", "3000.00"))
        self.assertEqual(self.api("gateway.payment.show", {"reference": "o-2"})["refunded"], "3000.00")
        with self.assertRaises(NotFound):
            self.api("gateway.payment.refund", {"reference": "r-3", "payment": "nope"})
        self.api("gateway.payment.pay_out", {"reference": "p-1", "amount": "100", "phone": "0754000111"})
        with self.assertRaises(Conflict):
            self.api("gateway.payment.refund", {"reference": "r-4", "payment": "p-1"})
        self.till.answer = "failed"
        failed = self.api("gateway.payment.pay_out", {"reference": "p-2", "amount": "100", "phone": "0754000111"})
        self.assertEqual(failed["status"], "failed")
        events = [json.loads(b)["event"] for _, b, _ in self.sender.posts]
        self.assertEqual(events, ["payment.succeeded", "payment.succeeded", "payment.succeeded", "payment.failed"])
        self.assertEqual([t["reference"] for t in self.api("gateway.payment.list")["items"]],
                         ["p-2", "p-1", "r-2", "o-2"])


class Callbacks(Base):
    def test_a_client_that_does_not_answer_is_asked_again_then_given_up(self):
        self.set_callback()
        self.sender.answers = [Sent(500, "answered 500"), Sent(None, "timed out")]
        self.api("gateway.payment.collect", {"reference": "o-1", "amount": "1", "phone": "0712345678"})
        d = self.manage("gateway.delivery.list")["items"][0]
        self.assertEqual((d["status"], d["attempts"], d["last_status"]), ("pending", 1, 500))
        self.as_system("gateway.delivery.send", {"id": d["id"]}, container=self.org["id"])
        self.as_system("gateway.delivery.send", {"id": d["id"]}, container=self.org["id"])
        d = self.manage("gateway.delivery.list")["items"][0]
        self.assertEqual((d["status"], d["attempts"]), ("delivered", 3))
        self.sender.answers = [Sent(503)] * rules.MOST_ATTEMPTS
        self.api("gateway.payment.collect", {"reference": "o-2", "amount": "1", "phone": "0712345678"})
        d = self.manage("gateway.delivery.list")["items"][0]
        for _ in range(rules.MOST_ATTEMPTS):
            self.as_system("gateway.delivery.send", {"id": d["id"]}, container=self.org["id"])
        d = self.manage("gateway.delivery.list")["items"][0]
        self.assertEqual((d["status"], d["attempts"]), ("failed", rules.MOST_ATTEMPTS))
        self.manage("gateway.delivery.resend", {"id": d["id"]})
        self.assertEqual(self.manage("gateway.delivery.list")["items"][0]["status"], "delivered")

    def test_without_an_address_callbacks_wait_and_plain_http_is_refused(self):
        self.api("gateway.payment.collect", {"reference": "o-1", "amount": "1", "phone": "0712345678"})
        d = self.manage("gateway.delivery.list")["items"][0]
        self.assertEqual(d["status"], "skipped")
        self.set_callback("http://shop.example/hooks", secret="")
        self.manage("gateway.delivery.resend", {"id": d["id"]})
        d = self.manage("gateway.delivery.list")["items"][0]
        self.assertEqual((d["status"], d["last_error"], self.sender.posts), ("pending", "the callback URL is not https",
                                                                             []))


class Testing(Base):
    def test_a_test_client_moves_no_money_and_its_callbacks_say_so(self):
        sandbox = Sandbox()
        with registry.use("payments.provider", self.till, sandbox):
            tester = self.client_system("Shop (test)", test=True)
            self.set_callback()
            self.as_system("kernel.settings.set", {"key": "gateway.test_callback_url",
                                                   "value": "https://shop.example/test-hooks"},
                           container=self.org["id"])
            t = self.api("gateway.payment.collect", {"reference": "o-1", "amount": "1000", "phone": "0712345678"},
                         tester)
            real = self.api("gateway.payment.collect", {"reference": "o-1", "amount": "1000",
                                                        "phone": "0712345678"})
            self.assertEqual((t["status"], t["test"], real["test"]), ("succeeded", True, False))
            urls = [(url, json.loads(body)["test"]) for url, body, _ in self.sender.posts]
            self.assertEqual(urls, [("https://shop.example/test-hooks", True), ("https://shop.example/hooks", False)])
            payment = self.manage("payments.place.show", {"id": self.manage("gateway.transaction.list",
                                                                            {"test": True})["items"][0]["payment"]})
            self.assertEqual((payment["provider"], payment["test"], payment["fee"]), ("sandbox", True, "0.00"))
            self.assertEqual(len(self.manage("gateway.transaction.list", {"test": False})["items"]), 1)
            clients = {c["name"]: c["test"] for c in self.manage("gateway.client.list")["items"]}
            self.assertEqual(clients, {"Shop": False, "Shop (test)": True})


class Access(Base):
    def test_clients_see_only_their_own_and_people_cannot_call_the_gateway(self):
        self.api("gateway.payment.collect", {"reference": "o-1", "amount": "1", "phone": "0712345678"})
        other = self.client_system("Other")
        with self.assertRaises(NotFound):
            self.api("gateway.payment.show", {"reference": "o-1"}, token=other)
        self.api("gateway.payment.collect", {"reference": "o-1", "amount": "2", "phone": "0712345678"}, token=other)
        everyone = self.manage("gateway.transaction.list")["items"]
        self.assertEqual(len(everyone), 2)
        self.assertEqual(len({t["client"] for t in everyone}), 2)
        collector = self.client_system("Till", ["gateway.collect"])
        with self.assertRaises(Forbidden):
            self.api("gateway.payment.pay_out", {"reference": "p-1", "amount": "1", "phone": "0712345678"},
                     token=collector)
        self.assertEqual(self.api("gateway.payment.list", token=collector)["items"], [])
        self.manage("gateway.client.remove", {"service_account": self.manage("gateway.client.list")["items"][0][
            "service_account"]})
        self.assertEqual(len(self.manage("gateway.client.list")["items"]), 2)
        with self.assertRaises(Forbidden):  # nor a service account the place did not add
            self.call("service.account.list", token=collector, container=self.org["id"], audience="manage")
        with self.assertRaises(Forbidden):
            self.call("gateway.payment.collect", {"reference": "o-9", "amount": "1", "phone": "0712345678"},
                      token=self.person("Stranger")[1], container=self.org["id"], audience="gateway")


class Layers(LayerTests):
    package = "siliconie.gateway"


@plugin("cardpage")
class CardPage(Till):
    label = "Card page"
    methods = ("mobile_money", "card")

    def __init__(self):
        super().__init__()
        self.charges = []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        if charge.method == "card":
            return Started(provider_ref=f"c-{charge.id[:8]}", status="sent", next_url="https://pay.example/c/1")
        return super().collect(ctx, charge)


class Cards(Base):
    def setUp(self):
        super().setUp()
        self.page = CardPage()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.page))
        self.addCleanup(stack.close)

    def test_a_card_collection_hands_back_the_checkout_page(self):
        self.assertEqual(self.api("gateway.payment.methods")["methods"], ["mobile_money", "card"])
        got = self.api("gateway.payment.collect", {
            "reference": "card-1", "amount": "25000", "method": "card", "email": "Asha@Example.com",
            "payer": {"name": "Asha M", "city": "Arusha"}, "return_url": "https://shop.example/thanks"})
        self.assertEqual((got["status"], got["method"], got["next_url"]), ("sent", "card", "https://pay.example/c/1"))
        charge = self.page.charges[-1]
        self.assertEqual((charge.method, charge.account, charge.return_url), ("card", "asha@example.com",
                                                                              "https://shop.example/thanks"))
        self.assertEqual((charge.payer["name"], charge.payer["email"]), ("Asha M", "Asha@Example.com"))
        again = self.api("gateway.payment.show", {"reference": "card-1"})
        self.assertEqual(again["next_url"], "https://pay.example/c/1")  # still open: the payer can go back to it
        for bad, field in (({"method": "bank"}, "method"), ({"method": "card", "return_url": "http://x.example"},
                                                            "return_url")):
            with self.assertRaises(Invalid) as err:
                self.api("gateway.payment.collect", {"reference": f"bad-{field}", "amount": "1",
                                                     "email": "a@b.co", "phone": "0712345678", **bad})
            self.assertIn(field, err.exception.fields)

    def test_mobile_money_is_still_the_default(self):
        got = self.api("gateway.payment.collect", {"reference": "mm-1", "amount": "500", "phone": "0712345678"})
        self.assertEqual((got["method"], got["next_url"]), ("mobile_money", ""))
