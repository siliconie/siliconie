import json
from contextlib import ExitStack
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from siliconie.kernel import Conflict, Forbidden, Incoming, Invalid, NotFound, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.testing import LayerTests

from siliconie.payments.application import payments, personal, routing
from siliconie.payments.domain import rules
from siliconie.payments.domain.errors import Rejected
from siliconie.payments.infrastructure.bridge import Callbacks
from siliconie.payments.interface import api
from siliconie.payments.interface.providers import (FAILED, SUCCEEDED, Declined, Outcome, Provider, Started)
from siliconie.payments.models import Payment
from support import PaymentsTestCase


@plugin("fake_pay")
class FakePay(Provider):
    """Mobile money in Tanzanian shillings; its service calls back with our id and its own."""

    label = "Fake Pay"
    methods = ("mobile_money",)
    currencies = ("TZS",)
    networks = ("Airtel", "Tigo")
    payouts = True
    callbacks = True

    def __init__(self):
        self.sent, self.answer, self.is_ready, self.declines, self.status = [], "sent", True, "", None

    def ready(self, ctx):
        return self.is_ready

    def _take(self, what, item):
        if self.declines:
            raise Declined(self.declines)
        self.sent.append((what, item))
        return Started(provider_ref=f"fp-{len(self.sent)}", status=self.answer)

    def collect(self, ctx, charge):
        return self._take("collect", charge)

    def pay_out(self, ctx, payout):
        return self._take("pay_out", payout)

    def check(self, ctx, payment):
        return self.status

    def receive(self, ctx, incoming):
        body = json.loads(incoming.body)
        if body.get("secret") != "s3cret":
            from siliconie.payments.interface.providers import NotSetUp

            raise NotSetUp()
        return [Outcome(succeeded=body["ok"], id=body.get("id", ""), provider_ref=body.get("ref", ""),
                        detail=body.get("why", ""), confirmed=body.get("confirmed", True))]


@plugin("other_pay")
class OtherPay(FakePay):
    label = "Other Pay"


@plugin("keyed_pay")
class KeyedPay(FakePay):
    """Ready only where its key is kept: on the platform, or on a place that has one of its own."""

    label = "Keyed Pay"
    platform_setup = True

    def ready(self, ctx):
        return bool(ctx.secret("keyed_pay/key"))

    def collect(self, ctx, charge):
        self.key = ctx.secret("keyed_pay/key")  # the setup it was given
        return super().collect(ctx, charge)


@plugin("card_co")
class CardCo(FakePay):
    """Cards in any currency, and it refunds charges itself."""

    label = "Card Co"
    methods = ("card",)
    currencies = ()
    networks = ()
    refunds = True

    def refund(self, ctx, refund):
        return self._take("refund", refund)

    def collect(self, ctx, charge):
        self.last = charge
        started = super().collect(ctx, charge)
        return Started(provider_ref=started.provider_ref, status=started.status,
                       next_url=f"https://cards.example/pay/{charge.id}")


@plugin("billing_cards")
class BillingCards(CardCo):
    """Cards that need the payer's billing address, as Selcom's checkout does."""

    label = "Billing Cards"
    card_fields = ("phone", "address", "city")


@plugin("sandbox_pay")
class SandboxPay(FakePay):
    """Moves no money: it carries test payments only (never ready for real ones)."""

    label = "Sandbox Pay"
    methods = ("mobile_money", "card")
    currencies = ()
    networks = ()
    sandbox = True
    refunds = True

    def __init__(self):
        super().__init__()
        self.answer, self.is_ready = "succeeded", False

    def refund(self, ctx, refund):
        return self._take("refund", refund)


class Base(PaymentsTestCase):
    def setUp(self):
        super().setUp()
        self.fake, self.cards = FakePay(), CardCo()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.fake, self.cards))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.manage("container.update", {"visibility": "public"})

    def manage(self, operation, data=None, token=None):
        return self.call(operation, data or {}, token=token or self.boss_token, container=self.org["id"],
                         audience="manage")

    def collect(self, amount="15000", account="0712 345 678", **more):
        return self.manage("payments.place.collect", {"amount": amount, "account": account, "network": "Airtel",
                                                      **more})

    def callback(self, body, name="payments.fake_pay"):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                status = Callbacks().receive(ctx, Incoming(name, json.dumps({"secret": "s3cret", **body}).encode(),
                                                           {}, {}))
        self.settle()
        return status

    def show(self, payment_id):
        return self.manage("payments.place.show", {"id": payment_id})


class Collecting(Base):
    def test_a_charge_waits_for_the_payer_and_settles_once(self):
        p = self.collect(description="Bread")
        self.assertEqual((p["status"], p["kind"], p["direction"], p["amount"], p["currency"], p["account"],
                          p["provider"]), ("sent", "charge", "in", "15000.00", "TZS", "0712345678", "fake_pay"))
        what, charge = self.fake.sent[0]
        self.assertEqual((what, charge.id, charge.amount, charge.network), ("collect", p["id"].replace("-", ""),
                                                                            Decimal("15000.00"), "Airtel"))
        self.assertTrue(Job.objects.filter(operation="payments.payment.check", status="queued").exists())

        with mock.patch("siliconie.payments.application.payments.PaymentSucceeded",
                        wraps=payments.PaymentSucceeded) as succeeded:
            self.assertEqual(self.callback({"ok": True, "id": charge.id}), 200)
            self.assertEqual(self.callback({"ok": False, "ref": "fp-1"}), 200)  # a second answer changes nothing
        self.assertEqual(succeeded.call_count, 1)
        shown = self.show(p["id"])
        self.assertEqual((shown["status"], shown["refundable"], shown["detail"]), ("succeeded", "15000.00", ""))

    def test_answers_must_be_genuine_and_for_the_provider_that_carries_the_payment(self):
        p = self.collect()
        with system_context(self.root.id) as ctx:
            with self.assertRaises(Forbidden):
                Callbacks().receive(ctx, Incoming("payments.fake_pay", b'{"ok": true}', {}, {}))
            with self.assertRaises(NotFound):
                Callbacks().receive(ctx, Incoming("payments.nobody", b"{}", {}, {}))
        self.callback({"ok": True, "id": p["id"].replace("-", "")}, name="payments.card_co")  # not its payment
        self.assertEqual(self.show(p["id"])["status"], "sent")

    def test_an_unchecked_callback_only_makes_payments_ask_the_provider(self):
        p = self.collect()
        self.callback({"ok": True, "ref": "fp-1", "confirmed": False})
        self.assertEqual(self.show(p["id"])["status"], "sent")  # the provider cannot tell yet
        self.fake.status = Outcome(succeeded=True)
        self.callback({"ok": False, "ref": "fp-1", "confirmed": False})
        self.assertEqual(self.show(p["id"])["status"], "succeeded")  # what the provider said, not the callback

    def test_a_provider_may_settle_at_once_or_decline(self):
        self.fake.answer = SUCCEEDED
        self.assertEqual(self.collect()["status"], "succeeded")
        self.fake.answer = FAILED
        self.assertEqual(self.collect()["status"], "failed")
        self.fake.declines = "Unknown number"
        p = self.collect()
        self.assertEqual((p["status"], p["detail"]), ("failed", "Unknown number"))

    def test_amounts_currencies_and_numbers_are_checked(self):
        for amount in ("0", "-5", "1.005", "lots", "NaN"):
            with self.assertRaises(Invalid) as caught:
                self.collect(amount=amount)
            self.assertEqual(caught.exception.fields, {"amount": "invalid_amount"})
        self.assertEqual(self.collect(amount="1.50")["amount"], "1.50")
        with self.assertRaises(Invalid) as caught:
            self.collect(account="call me")
        self.assertEqual(caught.exception.fields, {"account": "invalid_account"})
        with self.assertRaises(Invalid):
            self.collect(currency="shillings")
        with self.assertRaises(Invalid):
            self.collect(method="cheque")
        self.assertEqual(Payment.objects.count(), 1)


class Routing(Base):
    def test_a_payment_goes_to_the_first_ready_provider_that_takes_it(self):
        self.assertEqual(self.collect(method="card", account="payer@example.com")["provider"], "card_co")
        with self.assertRaises(Conflict) as caught:  # nobody takes Halopesa
            self.collect(network="Halopesa")
        self.assertEqual(caught.exception.code, "payments_not_set_up")
        with self.assertRaises(Conflict):  # nor US dollars by mobile money
            self.collect(currency="USD")
        self.fake.is_ready = False
        with self.assertRaises(Conflict):
            self.collect()
        self.fake.is_ready = True
        self.as_system("kernel.settings.set", {"key": "payments.providers", "value": ["card_co"]},
                       container=self.org["id"])
        with self.assertRaises(Conflict):  # this place uses cards only
            self.collect()

    def test_rules_choose_providers_by_purpose_kind_and_method_and_a_business_comes_first(self):
        other = OtherPay()
        with registry.use("payments.provider", self.fake, self.cards, other):
            self.assertEqual(self.collect()["provider"], "fake_pay")  # no rules: the order installed
            self.as_system("kernel.settings.set", {"key": "payments.routes", "value": [
                {"purpose": "*", "kind": "charge", "method": "mobile_money", "providers": ["other_pay", "fake_pay"]},
                {"purpose": "pos", "kind": "*", "method": "*", "providers": ["fake_pay"]},
                {"purpose": "pos.refund", "kind": "*", "method": "*", "providers": ["card_co"]},
            ]})
            self.assertEqual(self.collect()["provider"], "other_pay")
            with system_context(self.org["id"]) as ctx:  # the package's rule
                self.assertEqual(api.collect(ctx, "100", "0754000111", purpose="pos.sale", network="Tigo")["provider"],
                                 "fake_pay")
            other.is_ready = False  # the next one in the rule
            self.assertEqual(self.collect()["provider"], "fake_pay")
            other.is_ready = True
            # a business's own rules come before the platform's
            self.as_system("kernel.settings.set", {"key": "payments.routes", "value": [
                {"purpose": "*", "kind": "*", "method": "mobile_money", "providers": ["fake_pay"]}]},
                container=self.org["id"])
            self.assertEqual(self.collect()["provider"], "fake_pay")
            self.assertEqual(self.collect(method="card", account="payer@example.com")["provider"], "card_co")
            with self.assertRaises(Invalid) as caught:
                self.as_system("kernel.settings.set", {"key": "payments.routes", "value": [
                    {"purpose": "*", "kind": "sometimes", "method": "*", "providers": ["fake_pay"]}]})
            self.assertEqual(caught.exception.fields, {"value": "rule_kind_invalid"})

    def test_a_card_asks_the_payer_only_what_the_provider_carrying_it_needs(self):
        billing = BillingCards()
        billing.is_ready = True
        self.cards.is_ready = True
        with registry.use("payments.provider", self.fake, self.cards, billing):
            with system_context(self.org["id"]) as ctx:
                self.assertEqual(api.card_fields(ctx, "TZS"), [])  # card_co carries it, and needs nothing more
            self.as_system("kernel.settings.set", {"key": "payments.routes", "value": [
                {"purpose": "paylink", "kind": "charge", "method": "card", "providers": ["billing_cards"]}]})
            with system_context(self.org["id"]) as ctx:
                self.assertEqual(api.card_fields(ctx, "TZS", "paylink.payment"), ["phone", "address", "city"])
                self.assertEqual(api.card_fields(ctx, "TZS", "pos.sale"), [])
                self.cards.is_ready = billing.is_ready = False
                self.assertEqual(api.card_fields(ctx, "TZS"), [])  # no card provider ready

    def test_rules_match_the_most_specific_first(self):
        rules_ = [{"purpose": "*", "kind": "*", "method": "*", "providers": ["a"]},
                  {"purpose": "paylink", "kind": "*", "method": "*", "providers": ["b"]},
                  {"purpose": "paylink.payment", "kind": "*", "method": "*", "providers": ["c"]},
                  {"purpose": "paylink", "kind": "charge", "method": "card", "providers": ["d"]}]
        self.assertEqual(rules.pick_rule(rules_, "paylink.payment", "charge", "card"), ["c"])
        self.assertEqual(rules.pick_rule(rules_, "paylink.pfm", "charge", "card"), ["d"])
        self.assertEqual(rules.pick_rule(rules_, "paylink.pfm", "charge", "mobile_money"), ["b"])
        self.assertEqual(rules.pick_rule(rules_, "pos.sale", "payout", "bank"), ["a"])
        self.assertIsNone(rules.pick_rule(rules_[1:], "pos.sale", "charge", "card"))
        with self.assertRaises(ValueError):
            rules.check_rules([rules_[0], rules_[0]])

    def test_staff_see_the_providers(self):
        self.cards.is_ready = False
        with system_context(self.root.id) as ctx:
            out = routing.overview(ctx)
        self.assertEqual([(x["name"], x["ready"], x["payouts"], x["refunds"], x["position"]) for x in out["items"]],
                         [("fake_pay", True, True, False, 1), ("card_co", False, True, True, 2)])


class Checkout(Base):
    def test_a_card_payer_pays_on_the_providers_page_with_the_details_it_needs(self):
        payer = {"name": "Asha  Juma", "email": "asha@example.com", "city": "Dar es Salaam", "country": "tz"}
        p = self.collect(method="card", account="Asha@Example.com", payer=payer,
                         return_url="https://shop.example/done")
        self.assertEqual((p["account"], p["next_url"]), ("asha@example.com", f"https://cards.example/pay/"
                                                                              f"{p['id'].replace('-', '')}"))
        self.assertEqual((self.cards.last.payer["name"], self.cards.last.payer["country"],
                          self.cards.last.return_url), ("Asha Juma", "TZ", "https://shop.example/done"))
        for bad in ({"payer": {"card_number": "4242"}}, {"payer": {"email": "nope"}},
                    {"return_url": "http://shop.example"}, {"account": "4242-4242"}):
            with self.assertRaises(Invalid):
                self.collect(**{"method": "card", "account": "asha@example.com", **bad})


class PayoutMethods(Base):
    def test_a_provider_may_send_by_methods_it_does_not_take_and_name_its_banks(self):
        self.fake.__class__ = type("BankPay", (FakePay,), {"payout_methods": ("mobile_money", "bank"),
                                                          "banks": ("CRDB", "NMB")})
        with system_context(self.org["id"]) as ctx:
            self.assertTrue(routing.takes(self.fake, "payout", "bank", "TZS", "crdb"))
            self.assertFalse(routing.takes(self.fake, "payout", "bank", "TZS", "Exim"))
            self.assertFalse(routing.takes(self.fake, "charge", "bank", "TZS", "CRDB"))
            self.assertTrue(routing.takes(self.fake, "refund", "mobile_money", "TZS", "Airtel"))
            self.assertEqual(routing.carrier(ctx, "payout", "bank", "TZS", "NMB")[0], "fake_pay")
        p = self.manage("payments.place.pay_out", {"amount": "100", "account": "0150 1234 5678", "method": "bank",
                                                   "network": "CRDB", "name": "Juma"})
        self.assertEqual((p["account"], p["status"]), ("015012345678", "sent"))
        overview = self.manage("payments.place.list", {})  # still listed with the rest
        self.assertEqual(overview["items"][0]["method"], "bank")


class Checking(Base):
    def test_without_an_answer_it_checks_less_often_then_expires_and_a_late_answer_still_counts(self):
        p = self.collect()
        self.assertEqual(self.manage("payments.place.check", {"id": p["id"]})["status"], "sent")
        row = Payment.objects.get(id=p["id"])
        row.check_until = row.sent_at
        row.save()
        with system_context(self.org["id"]) as ctx:
            payments.check(ctx, row.id)
        self.assertEqual(self.show(p["id"])["status"], "expired")
        self.fake.status = Outcome(succeeded=True)
        self.assertEqual(self.manage("payments.place.check", {"id": p["id"]})["status"], "succeeded")

    def test_the_check_job_settles_a_payment_its_provider_answers_for(self):
        p = self.collect()
        self.fake.status = Outcome(succeeded=False, detail="Timed out")
        Job.objects.filter(operation="payments.payment.check").update(run_at=Payment.objects.get().created_at)
        self.settle()
        self.assertEqual((self.show(p["id"])["status"], self.show(p["id"])["detail"]), ("failed", "Timed out"))

    def test_the_wait_grows_between_checks(self):
        p = self.collect()
        row = Payment.objects.get(id=p["id"])
        row.sent_at -= timedelta(minutes=20)
        row.save()
        Job.objects.all().delete()
        with system_context(self.org["id"]) as ctx:
            payments.check(ctx, row.id)
        job = Job.objects.get(operation="payments.payment.check")
        self.assertGreater(job.run_at - row.sent_at, timedelta(minutes=39))


class PayingOut(Base):
    def test_owners_pay_out_and_managers_may_not(self):
        p = self.manage("payments.place.pay_out", {"amount": "5000", "account": "+255754000111",
                                                   "network": "Tigo", "name": "Juma Ali"})
        self.assertEqual((p["kind"], p["direction"], p["status"], p["account_name"]),
                         ("payout", "out", "sent", "Juma Ali"))
        self.assertEqual(self.fake.sent[0][1].name, "Juma Ali")
        helper, helper_token = self.person("Neema")
        self.call("container.join", token=helper_token, container=self.org["id"])
        self.grant_command(helper, "manager", self.org["id"])
        with self.assertRaises(Forbidden):
            self.manage("payments.place.pay_out", {"amount": "1", "account": "0712345678"}, token=helper_token)
        self.assertEqual(self.manage("payments.place.list", {}, token=helper_token)["items"][0]["id"], p["id"])


class Refunding(Base):
    def paid(self, **more):
        self.fake.answer = self.cards.answer = SUCCEEDED
        p = self.collect(**more)
        self.fake.answer = self.cards.answer = "sent"
        return p

    def test_a_refund_without_a_refund_api_pays_the_payer_back(self):
        charge = self.paid()
        r = self.manage("payments.place.refund", {"id": charge["id"], "amount": "5000"})
        self.assertEqual((r["kind"], r["refund_of"], r["amount"], r["account"], r["network"]),
                         ("refund", charge["id"], "5000.00", "0712345678", "Airtel"))
        self.assertEqual(self.fake.sent[-1][0], "pay_out")
        self.assertEqual(self.show(charge["id"])["refundable"], "10000.00")  # held while it is on its way
        with self.assertRaises(Invalid) as caught:
            self.manage("payments.place.refund", {"id": charge["id"], "amount": "10000.01"})
        self.assertEqual(caught.exception.fields, {"amount": "refund_too_large"})
        self.callback({"ok": True, "id": r["id"].replace("-", "")})
        shown = self.show(charge["id"])
        self.assertEqual((shown["refunded"], shown["refundable"], len(shown["refunds"])), ("5000.00", "10000.00", 1))
        rest = self.manage("payments.place.refund", {"id": charge["id"]})  # all that is left
        self.assertEqual(rest["amount"], "10000.00")
        self.callback({"ok": False, "id": rest["id"].replace("-", "")})  # it failed: the money is still here
        self.assertEqual(self.show(charge["id"])["refundable"], "10000.00")

    def test_a_provider_that_refunds_does_it_itself(self):
        charge = self.paid(method="card", account="payer@example.com", network="")
        self.manage("payments.place.refund", {"id": charge["id"]})
        what, refund = self.cards.sent[-1]
        self.assertEqual((what, refund.charge_ref, refund.amount), ("refund", "fp-1", Decimal("15000.00")))
        self.assertEqual(self.fake.sent, [])

    def test_only_a_charge_that_succeeded_is_given_back(self):
        waiting = self.collect()
        with self.assertRaises(Invalid) as caught:
            self.manage("payments.place.refund", {"id": waiting["id"]})
        self.assertEqual(caught.exception.fields, {"payment": "not_refundable"})
        with self.assertRaises(NotFound):  # nor from another place
            with system_context(self.root.id) as ctx:
                payments.refund(ctx, waiting["id"])


class TestPayments(Base):
    def setUp(self):
        super().setUp()
        self.sandbox = SandboxPay()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.fake, self.cards, self.sandbox))
        self.addCleanup(stack.close)

    def test_a_test_payment_goes_to_the_sandbox_moves_no_money_and_is_kept_apart(self):
        real = self.collect()
        test = self.collect(test=True)
        self.assertEqual((real["provider"], real["test"]), ("fake_pay", False))
        self.assertEqual((test["provider"], test["test"], test["status"], test["fee"]),
                         ("sandbox_pay", True, "succeeded", "0.00"))
        listed = lambda **more: [p["id"] for p in self.manage("payments.place.list", more)["items"]]
        self.assertEqual(listed(), [real["id"]])
        self.assertEqual(listed(test=True), [test["id"]])
        given = self.manage("payments.place.refund", {"id": test["id"]})
        self.assertEqual((given["provider"], given["test"], given["status"]), ("sandbox_pay", True, "succeeded"))
        out = self.manage("payments.place.pay_out", {"amount": "500", "account": "0712345678", "test": True})
        self.assertEqual((out["provider"], out["test"], out["status"]), ("sandbox_pay", True, "succeeded"))

    def test_totals_count_every_payment_of_the_period_not_just_a_page(self):
        from datetime import timedelta

        from django.utils import timezone

        for _ in range(3):
            self.collect(amount="1000")
        self.callback({"ok": True, "ref": "fp-1"})
        self.callback({"ok": True, "ref": "fp-2"})
        self.callback({"ok": False, "ref": "fp-3"})
        self.collect(amount="2500", test=True)  # a test payment counts only with test
        since = (timezone.now() - timedelta(hours=1)).isoformat()
        got = self.manage("payments.place.totals", {"since": since})["items"]
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["in"], got[0]["in_count"], got[0]["failed_count"]), ("2000.00", 2, 1))
        self.assertEqual(self.manage("payments.place.totals", {"since": since, "test": True})["items"][0]["in"],
                         "2500.00")
        later = timezone.now() + timedelta(hours=1)
        self.assertEqual(self.manage("payments.place.totals", {"since": later.isoformat(),
                                                               "until": (later + timedelta(hours=1)).isoformat()})
                         ["items"], [])
        with self.assertRaises(Invalid):
            self.manage("payments.place.totals", {"since": since, "until": since})

    def test_a_sandbox_provider_never_carries_a_real_payment_and_tests_can_be_turned_off(self):
        self.fake.is_ready = False
        with self.assertRaises(Conflict):
            self.collect()  # the sandbox is not ready for real money
        self.manage("kernel.settings.set", {"key": "payments.sandbox", "value": False})
        with self.assertRaises(Conflict) as refused:
            self.collect(test=True)
        self.assertEqual(refused.exception.code, "test_payments_off")

    def test_a_gate_can_hold_real_money_back_but_not_tests_or_refunds(self):
        from siliconie.payments.interface.providers import Gate

        class Locked(Gate):
            def allows(self, ctx, kind):
                return False

        self.assertEqual(self.manage("payments.place.live", {}), {"charges": True, "payouts": True, "sandbox": True})
        real = self.collect()
        self.callback({"ok": True, "ref": "fp-1"})
        with registry.use("payments.gate", Locked()):
            self.assertEqual(self.manage("payments.place.live", {})["charges"], False)
            with self.assertRaises(Forbidden) as refused:
                self.collect()
            self.assertEqual(refused.exception.code, "live_payments_locked")
            with self.assertRaises(Forbidden):
                self.manage("payments.place.pay_out", {"amount": "500", "account": "0712345678"})
            self.assertEqual(self.collect(test=True)["status"], "succeeded")
            self.assertEqual(self.manage("payments.place.refund", {"id": real["id"]})["kind"], "refund")
            self.assertFalse(api.live_allowed(system_context(self.org["id"]).__enter__()))


class Packages(Base):
    def test_other_packages_take_money_for_their_records_and_hear_what_became_of_it(self):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                p = api.collect(ctx, "2500", "0754000111", purpose="school.fee", reference="term-1",
                                network="Tigo")
                with self.assertRaises(Invalid):
                    api.collect(ctx, "1", "0754000111", purpose="Fees!")
        self.assertEqual((p["purpose"], p["reference"]), ("school.fee", "term-1"))
        from siliconie.kernel.models import OutboxEvent

        self.callback({"ok": True, "ref": "fp-1"})
        event = OutboxEvent.objects.get(name="payments.payment.succeeded")
        self.assertEqual((event.payload["purpose"], event.payload["reference"], event.payload["amount"]),
                         ("school.fee", "term-1", "2500.00"))
        with system_context(self.org["id"]) as ctx:
            self.assertEqual(api.payment(ctx, p["id"])["refundable"], "2500.00")


class People(Base):
    def test_people_see_their_own_payments_and_closing_an_account_forgets_them(self):
        payer, payer_token = self.person("Asha")
        self.call("container.join", token=payer_token, container=self.org["id"])
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                mine = api.collect(ctx, "100", "0712345678", purpose="shop.order", person=payer.id)
        self.collect()
        listed = self.call("payments.payment.list", {}, token=payer_token, container=self.org["id"])
        self.assertEqual([x["id"] for x in listed["items"]], [str(mine["id"])])
        with self.assertRaises(NotFound):
            self.call("payments.payment.show", {"id": self.manage("payments.place.list")["items"][0]["id"]},
                      token=payer_token, container=self.org["id"])
        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, payer.id)["payments"]), 1)
            personal.erase(ctx, payer.id)
        row = Payment.objects.get(id=mine["id"])
        self.assertEqual((row.person, row.account, str(row.amount)), (None, "•••••••678", "100.00"))


    def test_a_way_to_pay_is_kept_only_when_asked_seen_only_by_its_owner_and_forgotten_on_closing(self):
        payer, token = self.person("Asha")
        other, other_token = self.person("Juma")
        self.call("container.join", token=token, container=self.org["id"])
        with self.assertRaises(Invalid):  # nothing is kept without their say
            self.call("payments.saved.add", {"kind": "mobile_money", "account": "0712 345 678"}, token=token,
                      container=self.org["id"])
        first = self.call("payments.saved.add", {"kind": "mobile_money", "account": "0712 345 678", "agree": True,
                                                 "network": "Airtel"}, token=token, container=self.org["id"])
        self.assertEqual((first["account"], first["preferred"], first["has_token"]), ("0712345678", True, False))
        card = api.keep_method(payer.id, "card", "asha@example.com", provider="cardco", token="tok-1",
                               label="Visa ending 4242")
        listed = self.call("payments.saved.list", {}, token=token, container=self.org["id"])["items"]
        self.assertEqual([(x["label"], x["preferred"]) for x in listed],
                         [("Visa ending 4242", True), ("07123…678", False)])
        self.assertNotIn("token", listed[0])  # the provider's handle never leaves the backend
        self.call("payments.saved.prefer", {"id": first["id"]}, token=token, container=self.org["id"])
        self.assertTrue(self.call("payments.saved.list", {}, token=token,
                                  container=self.org["id"])["items"][0]["preferred"])
        self.assertEqual(self.call("payments.saved.list", {}, token=other_token)["items"], [])
        with self.assertRaises(NotFound):  # someone else cannot remove it
            self.call("payments.saved.remove", {"id": card["id"]}, token=other_token)
        self.call("payments.saved.remove", {"id": card["id"]}, token=token, container=self.org["id"])
        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, payer.id)["saved_methods"]), 1)
            personal.erase(ctx, payer.id)
        self.assertEqual(self.call("payments.saved.list", {}, token=token, container=self.org["id"])["items"], [])
        del other

class PlatformSetup(Base):
    """Staff set a provider up once, on the platform; a business that stands on its own uses that setup, unless it
    has its own."""

    def setUp(self):
        super().setUp()
        self.keyed = KeyedPay()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.keyed))
        self.addCleanup(stack.close)
        self.keep = registry.one("kernel.secret_store")

    def test_a_business_without_its_own_setup_uses_the_platforms(self):
        with self.assertRaises(Conflict):
            self.collect()  # set up nowhere: nothing carries it
        self.keep.put(self.root.id, "keyed_pay/key", "platform-key", None)
        p = self.collect()
        self.assertEqual((p["provider"], p["status"], self.keyed.key), ("keyed_pay", "sent", "platform-key"))
        with system_context(self.org["id"]) as ctx:
            self.assertEqual(routing.methods(ctx, "TZS"), ["mobile_money"])
            seen = routing.setup_context(ctx, self.keyed)
            self.assertEqual(seen.container.id, self.root.id)  # the provider reads the platform's setup...
        self.assertEqual(str(Payment.objects.get(id=p["id"]).container_id), self.org["id"])  # ...the money is theirs

    def test_a_provider_that_is_not_set_up_by_the_platform_never_borrows_its_setup(self):
        self.keep.put(self.root.id, "keyed_pay/key", "platform-key", None)
        with mock.patch.object(KeyedPay, "platform_setup", False), self.assertRaises(Conflict):
            self.collect()

    def test_a_payout_through_the_platforms_account_needs_the_money_held(self):
        self.keep.put(self.root.id, "keyed_pay/key", "platform-key", None)
        payout = {"amount": "5000", "account": "+255754000111", "network": "Tigo"}
        with self.assertRaises(Conflict) as caught:
            self.manage("payments.place.pay_out", payout)
        self.assertEqual(caught.exception.code, "payout_needs_custody")
        self.assertFalse(Payment.objects.filter(kind="payout").exists())  # nothing was sent or kept
        # Its own key with the provider: its own money, so it may.
        self.keep.put(self.ref(self.org["id"]).id, "keyed_pay/key", "own-key", None)
        self.assertEqual(self.manage("payments.place.pay_out", payout)["status"], "sent")

    def test_a_business_with_its_own_setup_keeps_it(self):
        self.keep.put(self.root.id, "keyed_pay/key", "platform-key", None)
        self.keep.put(self.ref(self.org["id"]).id, "keyed_pay/key", "own-key", None)
        with system_context(self.org["id"]) as ctx:
            self.assertEqual(routing.setup_context(ctx, self.keyed).container.id, ctx.container.id)
            self.assertEqual(ctx.secret("keyed_pay/key"), "own-key")


class Rules(PaymentsTestCase):
    def test_statuses_move_one_way(self):
        self.assertTrue(rules.can_move("sent", "expired"))
        self.assertTrue(rules.can_move("expired", "succeeded"))
        self.assertFalse(rules.can_move("succeeded", "failed"))
        self.assertFalse(rules.can_move("failed", "succeeded"))
        with self.assertRaises(Rejected):
            rules.check_purpose("finance")
        self.assertTrue(rules.serves(["mobile_money"], ["TZS"], ["Airtel"], "mobile_money", "TZS", "airtel"))


class Layers(LayerTests):
    package = "siliconie.payments"
