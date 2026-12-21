import threading
from contextlib import ExitStack
from decimal import Decimal
from uuid import UUID, uuid4

from django.db import connection, transaction
from django.db.models import Sum
from django.test import SimpleTestCase, TransactionTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, new_id, plugin, registry
from siliconie.kernel.context import ActorRef, ContainerRef, Context
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.credit.application import customers as customers_app
from siliconie.credit.application import ledger, personal
from siliconie.credit.domain import entities as e
from siliconie.credit.domain import rules
from siliconie.credit.domain.errors import Refused, Rejected
from siliconie.credit.interface import api as credit
from siliconie.credit.models import Movement
from siliconie.finance.interface import api as finance
from siliconie.finance.models import Line
from siliconie.payments.interface.providers import Provider, Started
from support import CreditTestCase

D = Decimal


@plugin("till")
class Till(Provider):
    """Mobile money whose payer confirms at once, or later, or not at all."""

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
    package = "siliconie.credit"


class Attacks(AttackTests):
    packages = ["credit"]


class Rules(SimpleTestCase):
    def test_money_is_exact_and_never_rounded(self):
        self.assertEqual(rules.amount("2000.5"), D("2000.50"))
        for bad in ("0", "-1", "1.001", "abc", "NaN", "Infinity", "1e40", None, ""):
            with self.subTest(bad=bad), self.assertRaises(Rejected):
                rules.amount(bad)
        self.assertEqual(rules.amount("-3", signed=True), D("-3.00"))
        self.assertEqual(rules.amount("0", zero=True), D("0.00"))

    def test_credit_never_goes_past_the_limit(self):
        c = e.Customer(id=uuid4(), container_id=uuid4(), name="Asha", limit=D("1000"), balance=D("900"))
        rules.may_owe_more(c, D("100"))
        with self.assertRaises(Refused):
            rules.may_owe_more(c, D("100.01"))
        c.frozen = True
        with self.assertRaises(Refused):
            rules.may_owe_more(c, D("1"))
        self.assertEqual(c.available, D("0"))
        with self.assertRaises(Refused):
            rules.may_owe_less(c, D("900.01"), keep_extra=False)
        rules.may_owe_less(c, D("900.01"), keep_extra=True)

    def test_how_much_of_a_limit_is_used(self):
        self.assertEqual([rules.used(D(b), D("1000")) for b in ("0", "899.99", "900", "1000", "1200")],
                         [e.FINE, e.FINE, e.NEAR, e.FULL, e.FULL])
        self.assertEqual(rules.used(D("5"), D("0")), e.FINE)


class Base(CreditTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")
        from siliconie.actor.application import actors

        self.handle = f"asha{self.asha.id.hex[:8]}"
        actors.claim_handle(self.asha.id, self.handle)

    def manage(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.boss_token, container=self.org["id"], audience="manage")

    def mine(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def customer(self, limit="10000", **extra):
        return self.manage("credit.customer.create", {"name": "Asha Juma", "phone": "+255 712 345 678",
                                                      "limit": limit, **extra})

    def charge(self, c, amount, **extra):
        return self.manage("credit.transaction.charge", {"customer": c["id"], "amount": amount, **extra})

    def books(self):
        return {a["code"]: D(a["balance"]) for a in self.manage("finance.account.list")["items"]}

    def owed(self, c):
        return D(self.manage("credit.customer.show", {"id": c["id"]})["balance"])

    def refused(self, code, operation, data, error=Conflict):
        with self.assertRaises(error) as caught:
            self.manage(operation, data)
        found = getattr(caught.exception, "code", None) or getattr(caught.exception, "fields", None)
        self.assertIn(code, str(found))

    def all_owed(self):
        """What every customer owes, as credit and as the books say: always the same."""
        total = self.manage("credit.receivables")["totals"]
        return D(total["owed"]) - D(total["in_advance"]), self.books()["1300"]

    def ctx(self):
        return system_context(UUID(self.org["id"]))


class Customers(Base):
    def test_a_customer_has_a_limit_and_can_be_found(self):
        c = self.customer(notes="Pays on Fridays")
        self.assertEqual((c["balance"], c["limit"], c["available"], c["currency"], c["phone"], c["used"]),
                         ("0.00", "10000.00", "10000.00", "TZS", "+255712345678", "fine"))
        self.customer(name="Baraka", phone="0755000111", limit="0")
        found = self.manage("credit.customer.list", {"search": "712 345"})["items"]
        self.assertEqual([x["name"] for x in found], ["Asha Juma"])
        self.assertEqual(len(self.manage("credit.customer.list", {"search": "a"})["items"]), 2)
        changed = self.manage("credit.customer.update", {"id": c["id"], "name": "Asha J.", "email": "A@Example.com"})
        self.assertEqual((changed["name"], changed["email"], changed["notes"]), ("Asha J.", "a@example.com",
                                                                                   "Pays on Fridays"))
        for field, value in (("phone", "12"), ("email", "nope"), ("name", " ")):
            with self.subTest(field=field), self.assertRaises(Invalid):
                self.manage("credit.customer.update", {"id": c["id"], field: value})

    def test_a_cashier_cannot_give_credit_and_another_place_sees_nothing(self):
        self.manage("container.update", {"visibility": "public"})
        cashier, token = self.person("Cashier")
        self.call("container.join", token=token, container=self.org["id"])
        self.grant_command(cashier, "cashier", self.org["id"])
        made = self.manage("credit.customer.create", {"name": "Neema"}, token=token)
        with self.assertRaises(Forbidden):
            self.manage("credit.customer.create", {"name": "Neema", "limit": "500"}, token=token)
        with self.assertRaises(Forbidden):
            self.manage("credit.account.limit", {"id": made["id"], "limit": "500"}, token=token)
        _, other_token, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("credit.customer.show", {"id": made["id"]}, token=other_token, container=other["id"],
                      audience="manage")

    def test_a_customer_leaves_only_when_nothing_is_owed(self):
        c = self.customer()
        self.charge(c, "500")
        self.refused("credit_not_settled", "credit.customer.deactivate", {"id": c["id"]})
        self.manage("credit.transaction.payment", {"customer": c["id"], "amount": "500"})
        self.assertTrue(self.manage("credit.customer.deactivate", {"id": c["id"]})["closed"])
        self.refused("credit_closed", "credit.transaction.charge", {"customer": c["id"], "amount": "1"})
        self.assertEqual(self.manage("credit.customer.list")["items"], [])
        self.assertFalse(self.manage("credit.customer.activate", {"id": c["id"]})["closed"])


class Ledger(Base):
    def test_a_charge_and_a_payment_are_in_the_books_and_sales_count_once(self):
        c = self.customer()
        moved = self.charge(c, "2500.50", note="Sugar and rice")
        self.assertEqual((moved["kind"], moved["delta"], moved["balance"]), ("charge", "2500.50", "2500.50"))
        self.assertIsNotNone(moved["entry"])
        books = self.books()
        self.assertEqual((books["1300"], books["4000"]), (D("2500.50"), D("2500.50")))
        self.manage("credit.transaction.payment", {"customer": c["id"], "amount": "1000", "method": "cash"})
        books = self.books()
        self.assertEqual((books["1300"], books["1000"], books["4000"]), (D("1500.50"), D("1000"), D("2500.50")))
        self.assertEqual(self.owed(c), D("1500.50"))
        self.assertEqual(self.all_owed(), (D("1500.50"), D("1500.50")))
        lines = self.manage("credit.transaction.list", {"customer": c["id"]})["items"]
        self.assertEqual([x["kind"] for x in lines], ["payment", "charge"])

    def test_the_limit_holds_and_freezing_stops_credit_not_payments(self):
        c = self.customer(limit="1000")
        self.charge(c, "900")
        self.refused("credit_over_limit", "credit.transaction.charge", {"customer": c["id"], "amount": "100.01"})
        self.refused("credit_over_limit", "credit.transaction.adjust",
                     {"customer": c["id"], "amount": "200", "reason": "Forgot the bread"})
        self.manage("credit.account.freeze", {"id": c["id"]})
        self.refused("credit_frozen", "credit.transaction.charge", {"customer": c["id"], "amount": "1"})
        self.manage("credit.transaction.payment", {"customer": c["id"], "amount": "100"})
        self.manage("credit.account.unfreeze", {"id": c["id"]})
        lowered = self.manage("credit.account.limit", {"id": c["id"], "limit": "500"})
        self.assertEqual((lowered["balance"], lowered["available"], lowered["used"]), ("800.00", "0.00", "full"))
        self.refused("credit_over_limit", "credit.transaction.charge", {"customer": c["id"], "amount": "1"})

    def test_paying_more_than_owed_needs_saying_so(self):
        c = self.customer()
        self.charge(c, "300")
        self.refused("credit_more_than_owed", "credit.transaction.payment", {"customer": c["id"], "amount": "301"})
        paid = self.manage("credit.transaction.payment", {"customer": c["id"], "amount": "500", "keep_extra": True,
                                                          "method": "mobile_money"})
        self.assertEqual(paid["balance"], "-200.00")
        self.assertEqual(self.all_owed(), (D("-200"), D("-200")))
        self.charge(c, "50")
        self.assertEqual(self.owed(c), D("-150"))

    def test_adjustments_need_a_reason_and_mistakes_are_undone_in_the_books_too(self):
        c = self.customer()
        sold = self.charge(c, "1000")
        with self.assertRaises(Invalid):
            self.manage("credit.transaction.adjust", {"customer": c["id"], "amount": "-100", "reason": ""})
        self.manage("credit.transaction.adjust", {"customer": c["id"], "amount": "-400", "reason": "Gave up on it"})
        self.assertEqual((self.books()["5000"], self.owed(c)), (D("400"), D("600")))
        undone = self.manage("credit.transaction.undo", {"id": sold["id"], "reason": "Wrong customer"})
        self.assertEqual((undone["kind"], undone["delta"], undone["undoes"]), ("undo", "-1000.00", sold["id"]))
        self.assertEqual((self.books()["4000"], self.owed(c)), (D("0"), D("-400")))
        self.refused("credit_already_undone", "credit.transaction.undo", {"id": sold["id"], "reason": "Again"})
        self.refused("credit_already_undone", "credit.transaction.undo", {"id": undone["id"], "reason": "Back"})
        self.assertEqual(self.all_owed(), (D("-400"), D("-400")))

    def test_a_charge_can_go_to_another_income_account_but_not_to_what_is_owed(self):
        c = self.customer()
        self.charge(c, "700", account="4900")
        self.assertEqual(self.books()["4900"], D("700"))
        for code in ("1300", "9999"):
            with self.subTest(code=code), self.assertRaises(Invalid):
                self.charge(c, "1", account=code)

    def test_who_owes_longest_comes_first(self):
        first, second = self.customer(name="First"), self.customer(name="Second", phone="")
        self.charge(first, "100")
        self.charge(second, "5000")
        self.charge(first, "100")
        self.manage("credit.transaction.payment", {"customer": first["id"], "amount": "150"})
        self.customer(name="Nobody")
        found = self.manage("credit.receivables")
        self.assertEqual([x["name"] for x in found["items"]], ["Second", "First"])
        self.assertEqual((found["totals"]["owed"], found["totals"]["owing"]), ("5050.00", 2))
        self.manage("credit.transaction.payment", {"customer": second["id"], "amount": "5000"})
        self.assertEqual([x["name"] for x in self.manage("credit.receivables")["items"]], ["First"])


class FromPackages(Base):
    def test_a_sale_is_charged_once_and_called_off_once(self):
        c = self.customer()
        with self.ctx() as ctx:
            first = credit.charge(ctx, c["id"], "1200", source="pos", reference="sale-1", note="Receipt 1")
            again = credit.charge(ctx, c["id"], "1200", source="pos", reference="sale-1")
            self.assertEqual(first["id"], again["id"])
            with self.assertRaises(Conflict):
                credit.charge(ctx, c["id"], "1300", source="pos", reference="sale-1")
            self.assertIsNone(credit.cancel(ctx, source="pos", reference="nothing", reason="x"))
            off = credit.cancel(ctx, source="pos", reference="sale-1", reason="Voided")
            self.assertEqual(off["id"], credit.cancel(ctx, source="pos", reference="sale-1", reason="Voided")["id"])
            with self.assertRaises(Conflict):
                credit.charge(ctx, c["id"], "1200", source="pos", reference="sale-1")
            self.assertEqual(credit.customer(ctx, c["id"])["balance"], "0.00")
        self.refused("credit_undone_elsewhere", "credit.transaction.undo", {"id": first["id"], "reason": "x"})
        self.assertEqual(Movement.objects.count(), 2)
        self.assertEqual(self.all_owed(), (D("0"), D("0")))


class Online(Base):
    def test_a_repayment_counts_once_the_money_comes_and_is_never_a_sale(self):
        c = self.customer()
        self.charge(c, "3000")
        self.till.answer = "sent"
        asked = self.manage("credit.repayment.ask", {"customer": c["id"], "amount": "1000"})
        self.assertEqual((asked["status"], asked["amount"]), ("waiting", "1000.00"))
        self.assertEqual(self.till.charges[-1].account, "+255712345678")
        self.assertEqual(self.owed(c), D("3000"))
        self.refused("credit_more_than_owed", "credit.repayment.ask", {"customer": c["id"], "amount": "2000.01"})
        self.till.answer = "succeeded"
        rest = self.manage("credit.repayment.ask", {"customer": c["id"]})
        self.assertEqual((rest["amount"], self.status(rest)), ("2000.00", "paid"))
        self.refused("credit_payment_waiting", "credit.repayment.ask", {"customer": c["id"]})
        self._settle(self.till.charges[0].id)
        self._settle(self.till.charges[0].id)  # a second answer changes nothing
        self.assertEqual(self.manage("credit.repayment.show", {"id": asked["id"]})["status"], "paid")
        books = self.books()
        self.assertEqual((self.owed(c), books["1300"], books["4000"], books["1100"]),
                         (D("0"), D("0"), D("3000"), D("3000")))
        self.assertEqual(Movement.objects.filter(kind="payment").count(), 2)

    def test_a_failed_repayment_changes_nothing_and_a_refund_is_owed_again(self):
        c = self.customer()
        self.charge(c, "800")
        self.till.answer = "failed"
        failed = self.manage("credit.repayment.ask", {"customer": c["id"]})
        self.assertEqual(self.status(failed), "failed")
        self.assertEqual(self.owed(c), D("800"))
        self.till.answer = "succeeded"
        self.manage("credit.repayment.ask", {"customer": c["id"], "phone": "0712000999"})
        paid = Movement.objects.get(kind="payment")
        self.refused("credit_paid_online", "credit.transaction.undo", {"id": str(paid.id), "reason": "x"})
        sent = self.manage("credit.repayment.refund", {"transaction": str(paid.id), "amount": "300",
                                                       "reason": "Paid twice"})
        self.assertEqual(sent["amount"], "300.00")
        self.assertEqual(self.owed(c), D("300"))
        self.assertEqual(self.all_owed(), (D("300"), D("300")))
        self.assertEqual(self.books()["4000"], D("800"))

    def test_without_a_phone_nobody_is_asked(self):
        c = self.customer(phone="")
        self.charge(c, "10")
        self.refused("credit_phone_needed", "credit.repayment.ask", {"customer": c["id"]})

    def status(self, asked):
        return self.manage("credit.repayment.show", {"id": asked["id"]})["status"]

    def _settle(self, payment_id):
        from siliconie.payments.application import payments
        from siliconie.payments.interface.providers import Outcome

        with self.captureOnCommitCallbacks(execute=True):
            with self.ctx() as ctx:
                payments.settle(ctx, UUID(str(payment_id)), Outcome(succeeded=True))
        self.settle()


class Mine(Base):
    def test_the_customer_sees_and_pays_what_they_owe_and_is_told(self):
        c = self.customer(handle=self.handle, notes="Slow payer")
        self.assertEqual(c["person"], str(self.asha.id))
        self.charge(c, "1500", note="Flour")
        accounts = self.mine("credit.mine")["items"]
        self.assertEqual([(a["balance"], a["place_name"]) for a in accounts], [("1500.00", "Boss Co")])
        self.assertNotIn("notes", accounts[0])
        lines = self.mine("credit.mine.statement", {"customer": c["id"]})["items"]
        self.assertEqual([(x["kind"], x["note"]) for x in lines], [("charge", "Flour")])
        paid = self.mine("credit.mine.pay", {"customer": c["id"], "amount": "500"})
        self.assertEqual((paid["status"], self.mine("credit.mine.repayment", {"id": paid["id"]})["status"]),
                         ("waiting", "paid"))
        self.assertEqual(self.owed(c), D("1000"))
        titles = [n["title"] for n in self.call("notifications.inbox.list", token=self.asha_token)["items"]]
        self.assertTrue(any("on credit at Boss Co" in t for t in titles), titles)

    def test_nobody_else_sees_it_and_leaving_keeps_the_debt(self):
        c = self.customer(handle=self.handle)
        self.charge(c, "100")
        _, juma_token = self.person("Juma")
        for op, data in (("credit.mine.statement", {"customer": c["id"]}), ("credit.mine.pay", {"customer": c["id"]}),
                         ("credit.mine.leave", {"customer": c["id"]})):
            with self.subTest(op=op), self.assertRaises(NotFound):
                self.mine(op, data, token=juma_token)
        self.assertEqual(self.mine("credit.mine", token=juma_token)["items"], [])
        self.mine("credit.mine.leave", {"customer": c["id"]})
        self.assertEqual(self.mine("credit.mine")["items"], [])
        self.assertEqual(self.owed(c), D("100"))

    def test_one_person_is_one_customer_per_place(self):
        self.customer(handle=self.handle)
        with self.assertRaises(Invalid):
            self.customer(name="Asha again", handle=self.handle)
        with self.assertRaises(Invalid):
            self.customer(name="Ghost", handle="nobody-has-this-handle")


class Personal(Base):
    def test_a_person_can_take_their_data_and_be_forgotten_while_the_debt_stays(self):
        c = self.customer(handle=self.handle)
        self.charge(c, "250")
        with self.ctx() as ctx:
            found = personal.export(ctx, self.asha.id)
            self.assertEqual(found["owes"][0]["balance"], "250.00")
            self.assertEqual(found["owes"][0]["movements"][0]["delta"], "250.00")
            self.assertIsNotNone(personal.export(ctx, self.boss.id)["recorded"])
            personal.forget(ctx, self.asha.id)
            self.assertIsNone(personal.export(ctx, self.asha.id))
        self.assertEqual(self.owed(c), D("250"))


class AtOnce(TransactionTestCase):
    """Four tills selling on credit to one customer at the same moment."""

    def test_the_limit_holds_when_charges_come_together(self):
        key = uuid4()
        place = ContainerRef(id=key, kind="organisation", path=(key,), boundary=key)

        def context():
            return Context(actor=ActorRef(uuid4(), "person"), container=place, request_id=new_id(),
                           now=timezone.now())

        with transaction.atomic():
            c = customers_app.create(context(), {"name": "Asha"}, limit="1000")
        barrier, out = threading.Barrier(4), []

        def run():
            try:
                barrier.wait(10)
                with transaction.atomic():
                    ledger.charge(context(), c.id, "600", "Sale")
                out.append("charged")
            except Refused as exc:
                out.append(exc.code)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        threads = [threading.Thread(target=run) for _ in range(4)]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        self.assertEqual(sorted(out), ["charged", *["credit_over_limit"] * 3])
        with transaction.atomic():
            ctx = context()
            owed = customers_app.get(ctx, c.id).balance
            receivable = finance.kept_account(ctx, "receivables")["id"]
        lines = Line.objects.filter(account_id=receivable).aggregate(d=Sum("debit"), c=Sum("credit"))
        self.assertEqual((owed, lines["d"] - lines["c"]), (D("600"), D("600")))
