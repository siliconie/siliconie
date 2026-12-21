import threading
from contextlib import ExitStack
from decimal import Decimal
from uuid import UUID, uuid4

from django.db import connection, transaction
from django.test import SimpleTestCase, TransactionTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, new_id, plugin, registry
from siliconie.kernel.context import ActorRef, ContainerRef, Context
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.billing.interface import api as billing
from siliconie.payments.application import ledger as books
from siliconie.payments.domain import ledger as g
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import Provider, Started
from siliconie.wallet.application import personal, wallets
from siliconie.wallet.application.ports import store
from siliconie.wallet.domain import entities as e
from siliconie.wallet.domain import rules
from siliconie.wallet.domain.errors import Rejected
from siliconie.wallet.infrastructure.provider import WalletProvider
from siliconie.wallet.models import Movement
from support import WalletTestCase

D = Decimal


@plugin("till")
class Till(Provider):
    """Mobile money whose payer confirms at once, or not at all."""

    label = "Till"
    methods = ("mobile_money",)
    refunds = True

    def __init__(self):
        self.answer, self.charges = "succeeded", []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer)

    def refund(self, ctx, refund):
        return Started(provider_ref=f"r-{refund.id[:8]}", status="succeeded")


class Layers(LayerTests):
    package = "siliconie.wallet"


class Attacks(AttackTests):
    packages = ["wallet"]


class Rules(SimpleTestCase):
    def test_money_is_exact_and_never_rounded(self):
        self.assertEqual(rules.amount("2500.5"), D("2500.50"))
        for wrong in ("0", "-5", "1.005", "abc", "NaN", "Infinity", "1e30"):
            with self.assertRaises(Rejected):
                rules.amount(wrong)

    def test_why_a_payment_cannot_go(self):
        w = e.Wallet(id=uuid4(), person_id=uuid4(), currency="TZS")
        self.assertEqual(rules.may_pay(None, D("0"), D("1")), "wallet_none")
        self.assertEqual(rules.may_pay(w, D("99.99"), D("100")), "wallet_short")
        self.assertEqual(rules.may_pay(w, D("100"), D("100")), "")
        w.status = e.FROZEN
        self.assertEqual(rules.may_pay(w, D("500"), D("100")), "wallet_frozen")


class Base(WalletTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till, WalletProvider()))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")
        self.custody(self.root.id)
        self.custody(UUID(self.org["id"]))

    def custody(self, place, held=True):
        with system_context(place) as ctx:
            books.set_custody(ctx, place, held)

    def mine(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def top_up(self, amount, token=None):
        return self.mine("wallet.top_up.start", {"amount": amount, "phone": "0754000111"}, token=token)

    def balance(self, token=None):
        found = self.mine("wallet.list", token=token)["items"]
        return D(found[0]["balance"]) if found else None

    def held(self, place):
        return books.held(place, "TZS").balance

    def invoice(self, total="20000"):
        data = {"currency": "TZS", "customer": str(self.asha.id),
                "lines": [{"description": "Lunch", "quantity": "1", "unit_price": total}]}
        made = self.call("billing.invoice.create", data, token=self.boss_token, container=self.org["id"],
                         audience="manage")
        self.call("billing.invoice.issue", {"id": made["id"]}, token=self.boss_token, container=self.org["id"],
                  audience="manage")
        return made["id"], self.mine("billing.invoice.view", {"id": made["id"]})["token"]

    def pay(self, link, amount=None, token=None):
        return self.mine("billing.public.pay", {"token": link, "method": "wallet",
                                                **({"amount": amount} if amount else {})}, token=token)

    def invoice_status(self, invoice):
        return self.call("billing.invoice.show", {"id": invoice}, token=self.boss_token, container=self.org["id"],
                         audience="manage")

    def inbox(self, token=None):
        return [n["title"] for n in self.call("notifications.inbox.list", token=token or self.asha_token)["items"]]


class TopUps(Base):
    def test_a_top_up_is_in_the_wallet_once_the_money_came(self):
        t = self.top_up("50000")
        self.assertEqual(self.mine("wallet.top_up.show", {"id": t["id"]})["status"], "done")
        self.assertEqual(self.balance(), D("50000"))
        self.assertEqual(self.till.charges[0].account, "0754000111")
        moved = self.mine("wallet.statement", {"wallet": self.mine("wallet.list")["items"][0]["id"]})["items"]
        self.assertEqual([(m["kind"], m["amount"], m["balance"]) for m in moved],
                         [("top_up", "50000.00", "50000.00")])
        self.assertIn("50,000.00 TZS is in your wallet", self.inbox())
        self.assertEqual(self.held(self.root.id), D("0"))  # all of it is in the wallet's escrow
        self.assertTrue(books.check()["balanced"])

    def test_a_failed_top_up_puts_nothing_in_and_says_so(self):
        self.till.answer = "failed"
        t = self.top_up("50000")
        self.assertEqual(self.mine("wallet.top_up.show", {"id": t["id"]})["status"], "failed")
        self.assertEqual(self.balance(), D("0"))
        self.assertIn("Your wallet top-up of 50,000.00 TZS did not go through", self.inbox())

    def test_no_wallets_until_the_platform_holds_money_and_a_wallet_has_a_limit(self):
        self.custody(self.root.id, False)
        with self.assertRaises(Conflict) as caught:
            self.top_up("1000")
        self.assertEqual(caught.exception.code, "wallet_not_ready")
        self.custody(self.root.id)
        self.till.answer = "sent"  # on its way: it counts towards the limit
        self.top_up("3000000")
        with self.assertRaises(Conflict) as caught:
            self.top_up("2500000")
        self.assertEqual(caught.exception.code, "wallet_over_limit")
        with self.assertRaises(Invalid):
            self.top_up("10.001")

    def test_one_wallet_per_currency_and_nobody_else_sees_it(self):
        self.top_up("1000")
        self.top_up("2000")
        mine = self.mine("wallet.list")["items"]
        self.assertEqual([(w["currency"], w["balance"]) for w in mine], [("TZS", "3000.00")])
        bob, bob_token = self.person("Bob")
        self.assertEqual(self.mine("wallet.list", token=bob_token)["items"], [])
        with self.assertRaises(NotFound):
            self.mine("wallet.statement", {"wallet": mine[0]["id"]}, token=bob_token)
        with self.assertRaises(NotFound):
            self.mine("wallet.top_up.show", {"id": self.top_up("500")["id"]}, token=bob_token)


class Paying(Base):
    def test_an_invoice_is_paid_from_the_wallet_and_the_place_has_the_money(self):
        self.top_up("50000")
        invoice, link = self.invoice("20000")
        paid = self.pay(link)
        self.assertEqual((paid["status"], paid["counted"]), ("verified", True))
        self.assertEqual(self.invoice_status(invoice)["status"], "paid")
        self.assertEqual(self.balance(), D("30000"))
        self.assertEqual(self.held(UUID(self.org["id"])), D("20000"))
        wallet = self.mine("wallet.list")["items"][0]["id"]
        last = self.mine("wallet.statement", {"wallet": wallet})["items"][0]
        self.assertEqual((last["kind"], last["amount"], last["place"]), ("payment", "-20000.00", self.org["id"]))
        self.assertEqual(last["place_name"], "Boss Co")
        self.assertEqual(len(self.till.charges), 1)  # the top-up only: nobody's phone was asked
        self.assertTrue(books.check()["balanced"])

    def test_short_frozen_or_without_a_wallet_nothing_moves(self):
        invoice, link = self.invoice("20000")
        failed = self.pay(link)
        self.assertEqual(failed["status"], "failed")
        self.top_up("15000")
        failed = self.pay(link)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(self.balance(), D("15000"))
        self.assertEqual(self.pay(link, "15000")["status"], "verified")  # part of it is fine
        self.top_up("5000")
        wallets.freeze(self.mine("wallet.list")["items"][0]["id"], True, "Checking")
        self.assertEqual(self.pay(link)["status"], "failed")
        with self.assertRaises(Conflict):
            self.top_up("1000")
        self.assertEqual(self.balance(), D("5000"))
        self.assertEqual(self.invoice_status(invoice)["balance"], "5000.00")

    def test_a_place_whose_money_the_platform_does_not_hold_cannot_take_wallets(self):
        self.top_up("50000")
        self.custody(UUID(self.org["id"]), False)
        _, link = self.invoice("20000")
        with self.assertRaises(Conflict) as caught:
            self.pay(link)
        self.assertEqual(caught.exception.code, "payments_not_set_up")
        self.assertEqual(self.balance(), D("50000"))

    def test_someone_else_cannot_spend_my_wallet_and_strangers_have_none(self):
        self.top_up("50000")
        bob, bob_token = self.person("Bob")
        _, link = self.invoice("20000")
        self.assertEqual(self.pay(link, token=bob_token)["status"], "failed")
        anonymous = self.call("billing.public.pay", {"token": link, "method": "wallet"})
        self.assertEqual(anonymous["status"], "failed")
        self.assertEqual(self.balance(), D("50000"))

    def test_a_refund_comes_back_into_the_wallet(self):
        self.top_up("50000")
        invoice, link = self.invoice("20000")
        self.pay(link)
        with system_context(UUID(self.org["id"])) as there:
            sent = billing.refund(there, UUID(invoice), D("8000"), "One dish was missing")
        self.settle()
        self.assertEqual([r["status"] for r in sent], ["succeeded"])
        self.assertEqual(self.balance(), D("38000"))
        self.assertEqual(self.held(UUID(self.org["id"])), D("12000"))
        self.assertIn("8,000.00 TZS came back to your wallet", self.inbox())
        wallet = self.mine("wallet.list")["items"][0]["id"]
        kinds = [(m["kind"], m["balance"]) for m in self.mine("wallet.statement", {"wallet": wallet})["items"]]
        self.assertEqual(kinds, [("refund", "38000.00"), ("payment", "30000.00"), ("top_up", "50000.00")])
        self.assertTrue(books.check()["balanced"])


class Personal(Base):
    def test_a_person_can_take_their_data_and_closing_freezes_the_money(self):
        self.top_up("1000")
        with system_context(self.root.id) as ctx:
            found = personal.export(ctx, self.asha.id)
            self.assertEqual(found["wallets"][0]["movements"][0]["amount"], "1000.00")
            self.assertEqual(personal.forget(ctx, self.asha.id), 0)
            from siliconie.wallet.application.wallets import account_closed

            account_closed(ctx, type("Closed", (), {"person": self.asha.id})())
        self.assertEqual(self.mine("wallet.list")["items"][0]["status"], "frozen")
        self.assertEqual(Movement.objects.count(), 1)


class AtOnce(TransactionTestCase):
    """Four shops taking payment from one wallet at the same moment."""

    def test_a_wallet_is_never_spent_twice(self):
        root, shop, person = uuid4(), uuid4(), uuid4()

        def at(key):
            return Context(actor=ActorRef(uuid4(), "person"), container=ContainerRef(
                id=key, kind="organisation", path=(key,), boundary=key), request_id=new_id(), now=timezone.now())

        with transaction.atomic():
            for place in (root, shop):
                books.set_custody(at(place), place, True)
            w = e.Wallet(id=uuid4(), person_id=person, currency="TZS", created_at=timezone.now())
            store().wallets.add(w)
            ctx = at(root)
            books.post(ctx, "fund-the-wallet", g.MOVE, "TZS",
                       [(books.platform(ctx, g.TREASURY, "TZS"), D("-1000")),
                        (books._escrow(root, e.escrow(w.id), "TZS"), D("1000"))])
        barrier, out = threading.Barrier(4), []

        def run():
            try:
                barrier.wait(10)
                with transaction.atomic():
                    paid = payments.collect(at(shop), "600", "wallet", purpose="shop.sale", method="wallet",
                                            currency="TZS",
                                            person=person)
                out.append(paid["status"] if paid["status"] != "failed" else paid["detail"])
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        threads = [threading.Thread(target=run) for _ in range(4)]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        self.assertEqual(sorted(out), ["succeeded", *["wallet_short"] * 3])
        self.assertEqual(wallets.balance(w), D("400"))
        self.assertEqual(books.held(shop, "TZS").balance, D("600"))
        self.assertEqual(Movement.objects.filter(wallet_id=w.id).count(), 1)
        self.assertTrue(books.check()["balanced"])
