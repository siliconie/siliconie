import tempfile
import threading
from contextlib import ExitStack
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from django.db import connection, transaction
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.payments.interface.providers import Provider, Started
from siliconie.pos.application import personal, selling
from siliconie.pos.domain import rules
from siliconie.pos.domain.errors import Refused, Rejected
from siliconie.pos.models import Sale
from siliconie.kernel import plugin
from support import PosTestCase

D = Decimal


@plugin("till")
class Till(Provider):
    """Mobile money (and cards, on a card page) whose payer confirms at once, later, or not at all."""

    label = "Till"
    methods = ("mobile_money", "card")
    refunds = True

    def __init__(self):
        self.answer, self.charges, self.refunds_ = "succeeded", [], []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        page = f"https://cards.example/pay/{charge.id[:8]}" if charge.method == "card" else ""
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer, next_url=page)

    def refund(self, ctx, refund):
        self.refunds_.append(refund)
        return Started(provider_ref=f"r-{refund.id[:8]}", status="succeeded")


class Layers(LayerTests):
    package = "siliconie.pos"


class Attacks(AttackTests):
    packages = ["pos"]


class Rules(SimpleTestCase):
    def test_lines_add_up_and_weighed_lines_come_to_the_cent(self):
        self.assertEqual(rules.wanted([{"variant": "a", "quantity": "2"}, {"variant": "b"}, {"variant": "a",
                                                                                           "quantity": "0.5"}]),
                         [("a", D("2.500")), ("b", D("1.000"))])
        for bad in ([], "x", [{"quantity": 1}], [{"variant": "a", "quantity": "0"}],
                    [{"variant": "a", "quantity": "1.0001"}], [{"variant": "a"}] * 201):
            with self.subTest(bad=bad), self.assertRaises(Rejected):
                rules.wanted(bad)
        self.assertEqual(rules.line_total(D("1180.00"), D("0.333")), D("392.94"))

    def test_cash_and_time(self):
        self.assertEqual(rules.cash(D("100"), None), (D("100"), D("0")))
        self.assertEqual(rules.cash(D("100"), D("150")), (D("150"), D("50")))
        with self.assertRaises(Refused):
            rules.cash(D("100"), D("99.99"))
        now = timezone.now()
        self.assertEqual(rules.sold_at(None, now), now)
        for bad in (now + timedelta(hours=1), now - timedelta(days=31), now.replace(tzinfo=None)):
            with self.subTest(bad=bad), self.assertRaises(Rejected):
                rules.sold_at(bad, now)


class Base(PosTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        disk = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        disk.enable()
        self.addCleanup(disk.disable)
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.soda = self.item("Soda", "1000", tracked=True, opening="10")  # 1180.00 with tax
        self.sugar = self.item("Sugar (kg)", "2500")

    def manage(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.boss_token, container=self.org["id"], audience="manage")

    def item(self, title, price, **extra):
        made = self.manage("inventory.item.create", {"title": title, "base_price": price, "tax_rate": "18"
                                                     if title == "Soda" else "0", **extra})
        self.manage("inventory.item.publish", {"id": made["id"]})
        return made["variants"][0]["id"]

    def sell(self, reference="t1-1", lines=None, **extra):
        return self.manage("pos.sale.create", {"reference": reference,
                                               "lines": lines or [{"variant": self.soda, "quantity": "2"}], **extra})

    def books(self):
        return {a["code"]: D(a["balance"]) for a in self.manage("finance.account.list")["items"]}

    def on_hand(self, variant=None):
        found = self.manage("inventory.item.list")["items"]
        for item in found:
            for v in self.manage("inventory.item.show", {"id": item["id"]})["variants"]:
                if v["id"] == (variant or self.soda):
                    return D(v["on_hand"])

    def available(self):
        for item in self.manage("inventory.item.list")["items"]:
            for v in self.manage("inventory.item.show", {"id": item["id"]})["variants"]:
                if v["id"] == self.soda:
                    return D(v["available"])

    def refused(self, code, operation, data, error=Conflict):
        with self.assertRaises(error) as caught:
            self.manage(operation, data)
        found = caught.exception.fields if isinstance(caught.exception, Invalid) else caught.exception.code
        self.assertIn(code, str(found))

    def show(self, sale):
        return self.manage("pos.sale.show", {"id": sale["id"]})


class Cash(Base):
    def test_a_cash_sale_takes_its_prices_from_inventory_and_is_in_the_books(self):
        sale = self.sell(lines=[{"variant": self.soda, "quantity": "2", "unit_price": "1"},
                                {"variant": self.sugar, "quantity": "0.5"}], tendered="5000", note="Counter 1")
        self.assertEqual((sale["status"], sale["number"], sale["total"], sale["tendered"], sale["change"]),
                         ("done", 1, "3610.00", "5000.00", "1390.00"))
        self.assertEqual([(x["title"], x["unit_price"], x["total"]) for x in sale["lines"]],
                         [("Soda", "1180.00", "2360.00"), ("Sugar (kg)", "2500.00", "1250.00")])
        books = self.books()
        self.assertEqual((books["1000"], books["4000"]), (D("3610"), D("3610")))
        self.assertEqual(self.on_hand(), D("8"))
        self.assertEqual(self.show(sale)["place_name"], "Boss Co")
        self.assertEqual(self.sell(reference="t1-2")["number"], 2)

    def test_sending_a_sale_again_answers_the_first_and_charges_once(self):
        first = self.sell(reference="till-7:42")
        again = self.sell(reference="till-7:42", lines=[{"variant": self.sugar, "quantity": "9"}])
        self.assertEqual(first["id"], again["id"])
        self.assertEqual((self.books()["1000"], self.on_hand(), Sale.objects.count()), (D("2360"), D("8"), 1))

    def test_what_a_till_cannot_sell(self):
        self.refused("pos_not_enough_cash", "pos.sale.create",
                     {"reference": "a", "lines": [{"variant": self.soda}], "tendered": "1000"})
        _, other_token, other = self.owner("Other")
        theirs = self.call("inventory.item.create", {"title": "Bread", "base_price": "800"}, token=other_token,
                           container=other["id"], audience="manage")["variants"][0]["id"]
        self.refused("pos_no_such_variant", "pos.sale.create", {"reference": "b", "lines": [{"variant": theirs}]},
                     Invalid)
        draft = self.manage("inventory.item.create", {"title": "Draft", "base_price": "10"})["variants"][0]["id"]
        self.refused("pos_not_for_sale", "pos.sale.create", {"reference": "c", "lines": [{"variant": draft}]})
        self.refused("pos_bad_method", "pos.sale.create",
                     {"reference": "d", "lines": [{"variant": self.soda}], "method": "cheque"}, Invalid)
        self.assertEqual(Sale.objects.count(), 0)

    def test_a_sale_rung_up_offline_falls_on_its_own_day(self):
        earlier = timezone.now() - timedelta(days=3)
        sale = self.sell(sold_at=earlier.isoformat())
        day = earlier.astimezone(__import__("zoneinfo").ZoneInfo("Africa/Dar_es_Salaam")).date()
        entry = self.manage("finance.entry.show", {"id": sale["entry"]})
        self.assertEqual(str(entry["date"]), str(day))
        found = self.manage("pos.summary", {"start": str(day)})
        self.assertEqual((found["totals"]["count"], found["totals"]["total"]), (1, "2360.00"))
        self.assertEqual(self.manage("pos.summary")["totals"]["count"], 0)

    def test_voiding_puts_stock_back_and_takes_the_money_out_of_the_books(self):
        sale = self.sell()
        with self.assertRaises(Invalid):
            self.manage("pos.sale.void", {"id": sale["id"], "reason": " "})
        voided = self.manage("pos.sale.void", {"id": sale["id"], "reason": "Rang up twice"})
        self.assertEqual((voided["status"], voided["void_reason"]), ("voided", "Rang up twice"))
        books = self.books()
        self.assertEqual((books["1000"], books["4000"], self.on_hand()), (D("0"), D("0"), D("10")))
        self.refused("pos_already_voided", "pos.sale.void", {"id": sale["id"], "reason": "Again"})
        found = self.manage("pos.summary")
        self.assertEqual((found["totals"]["count"], found["totals"]["voided"], found["totals"]["voided_total"]),
                         (0, 1, "2360.00"))

    def test_a_cashier_sells_but_does_not_void(self):
        self.manage("container.update", {"visibility": "public"})
        cashier, token = self.person("Neema")
        self.call("container.join", token=token, container=self.org["id"])
        self.grant_command(cashier, "cashier", self.org["id"])
        sale = self.manage("pos.sale.create", {"reference": "n1", "lines": [{"variant": self.soda}]}, token=token)
        with self.assertRaises(Forbidden):
            self.manage("pos.sale.void", {"id": sale["id"], "reason": "x"}, token=token)
        found = self.manage("pos.summary")
        self.assertEqual([(c["name"], c["count"]) for c in found["cashiers"]], [("Neema", 1)])
        self.assertEqual([x["id"] for x in self.manage("pos.sale.list", {"cashier": str(cashier.id)})["items"]],
                         [sale["id"]])
        inbox = [n["title"] for n in self.call("notifications.inbox.list", token=self.boss_token)["items"]]
        self.assertNotIn("Receipt 1 voided", inbox)
        self.manage("pos.sale.void", {"id": sale["id"], "reason": "Wrong item"})
        with self.assertRaises((Forbidden, NotFound)):  # elsewhere their role is nothing
            self.call("pos.sale.show", {"id": sale["id"]}, token=token, container=self.root.id, audience="manage")


class Credit(Base):
    def test_a_sale_on_credit_is_owed_by_the_customer_and_voided_there(self):
        customer = self.manage("credit.customer.create", {"name": "Asha", "limit": "3000"})
        sale = self.sell(method="credit", customer=customer["id"])
        self.assertEqual((sale["status"], sale["entry"]), ("done", None))
        self.assertEqual(self.manage("credit.customer.show", {"id": customer["id"]})["balance"], "2360.00")
        books = self.books()
        self.assertEqual((books["1300"], books["4000"], books["1000"]), (D("2360"), D("2360"), D("0")))
        self.refused("credit_over_limit", "pos.sale.create",
                     {"reference": "t1-2", "lines": [{"variant": self.soda}], "method": "credit",
                      "customer": customer["id"]})
        self.assertEqual((Sale.objects.count(), self.on_hand()), (1, D("8")))
        self.refused("required", "pos.sale.create",
                     {"reference": "t1-3", "lines": [{"variant": self.soda}], "method": "credit"}, Invalid)
        self.manage("pos.sale.void", {"id": sale["id"], "reason": "Returned"})
        self.assertEqual(self.manage("credit.customer.show", {"id": customer["id"]})["balance"], "0.00")
        self.assertEqual((self.books()["1300"], self.books()["4000"], self.on_hand()), (D("0"), D("0"), D("10")))


class Mobile(Base):
    def test_a_mobile_sale_holds_stock_until_the_money_comes_and_finance_books_it(self):
        self.till.answer = "sent"
        sale = self.sell(method="mobile_money", phone="0712345678")
        self.assertEqual(sale["status"], "waiting")
        self.assertEqual((self.on_hand(), self.available(), self.books()["4000"]), (D("10"), D("8"), D("0")))
        self.refused("required", "pos.sale.create",
                     {"reference": "x", "lines": [{"variant": self.soda}], "method": "mobile_money"}, Invalid)
        self._settle(self.till.charges[0].id)
        self._settle(self.till.charges[0].id)
        shown = self.show(sale)
        books = self.books()
        self.assertEqual((shown["status"], self.on_hand(), self.available()), ("done", D("8"), D("8")))
        self.assertEqual((books["1100"], books["4000"]), (D("2360"), D("2360")))
        self.manage("pos.sale.void", {"id": sale["id"], "reason": "Returned"})
        books = self.books()
        self.assertEqual((self.show(sale)["status"], len(self.till.refunds_), self.on_hand()), ("voided", 1, D("10")))
        self.assertEqual((books["1100"], books["4000"], books["4100"]), (D("0"), D("2360"), D("-2360")))

    def test_a_failed_payment_lets_the_stock_go_and_books_nothing(self):
        self.till.answer = "failed"
        sale = self.sell(method="mobile_money", phone="0712345678")
        self.assertEqual(self.show(sale)["status"], "failed")
        self.assertEqual((self.available(), self.on_hand(), self.books()["4000"]), (D("10"), D("10"), D("0")))
        self.refused("pos_sale_failed", "pos.sale.void", {"id": sale["id"], "reason": "x"})

    def test_money_that_comes_after_the_sale_was_called_off_goes_back(self):
        self.till.answer = "sent"
        sale = self.sell(method="mobile_money", phone="0712345678")
        self.manage("pos.sale.void", {"id": sale["id"], "reason": "Buyer walked away"})
        self.assertEqual(self.available(), D("10"))
        self._settle(self.till.charges[0].id)
        self.assertEqual((self.show(sale)["status"], len(self.till.refunds_), self.on_hand()), ("voided", 1, D("10")))
        self.assertEqual(self.books()["1100"], D("0"))

    def test_a_card_sale_waits_on_the_card_page_and_is_booked_once_paid(self):
        self.till.answer = "sent"
        sale = self.sell(method="card", phone="buyer@example.com")
        charge = self.till.charges[0]
        self.assertEqual((sale["status"], sale["method"], charge.method, charge.payer.get("email")),
                         ("waiting", "card", "card", "buyer@example.com"))
        self.assertTrue(sale["next_url"].startswith("https://cards.example/pay/"))
        self.assertEqual(self.show(sale)["next_url"], sale["next_url"])
        self.assertEqual(self.available(), D("8"))  # the stock waits for the card too
        self._settle(charge.id)
        shown = self.show(sale)
        self.assertEqual((shown["status"], shown["next_url"], self.on_hand()), ("done", "", D("8")))
        self.assertEqual(self.books()["4000"], D("2360"))

    def test_mobile_money_is_paid_now(self):
        self.refused("pos_mobile_money_now", "pos.sale.create",
                     {"reference": "x", "lines": [{"variant": self.soda}], "method": "mobile_money",
                      "phone": "0712345678", "sold_at": (timezone.now() - timedelta(hours=1)).isoformat()}, Invalid)

    def _settle(self, payment_id):
        from siliconie.payments.application import payments
        from siliconie.payments.interface.providers import Outcome

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(UUID(self.org["id"])) as ctx:
                payments.settle(ctx, UUID(str(payment_id)), Outcome(succeeded=True))
        self.settle()


class Personal(Base):
    def test_a_cashier_can_take_their_data_and_be_forgotten_while_the_sales_stay(self):
        sale = self.sell()
        with system_context(UUID(self.org["id"])) as ctx:
            self.assertEqual(personal.export(ctx, self.boss.id)["sold"][0]["total"], "2360.00")
            personal.forget(ctx, self.boss.id)
            self.assertIsNone(personal.export(ctx, self.boss.id))
        self.assertIsNone(self.show(sale)["cashier"])


class AtOnce(TransactionTestCase):
    """Two tills, and one till sending the same sale twice at the same moment."""

    def test_a_sale_sent_twice_at_once_is_made_once_and_numbers_never_repeat(self):
        from siliconie.kernel import new_id
        from siliconie.kernel.context import ActorRef, ContainerRef, Context
        from siliconie.inventory.application import items
        from uuid import uuid4

        key = uuid4()
        place = ContainerRef(id=key, kind="organisation", path=(key,), boundary=key)

        def context():
            return Context(actor=ActorRef(uuid4(), "person"), container=place, request_id=new_id(),
                           now=timezone.now())

        with transaction.atomic():
            ctx = context()
            made = items.create(ctx, {"title": "Soda", "base_price": "1000"}, None)
            items.publish(ctx, made.id)
        from siliconie.inventory.application.ports import store as inventory_store

        variant = str(inventory_store().variants.of(made.id)[0].id)
        barrier, out = threading.Barrier(4), []

        def run(reference):
            try:
                barrier.wait(10)
                with transaction.atomic():
                    out.append(selling.sell(context(), reference, [{"variant": variant}], "cash").id)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(r,)) for r in ("same", "same", "other", "third")]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        self.assertTrue(all(isinstance(x, UUID) for x in out), out)
        self.assertEqual(len(set(out)), 3)
        self.assertEqual(sorted(Sale.objects.values_list("number", flat=True)), [1, 2, 3])
