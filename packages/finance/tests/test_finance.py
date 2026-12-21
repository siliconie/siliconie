from contextlib import ExitStack

from siliconie.kernel import Conflict, Forbidden, Invalid, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.finance.interface import api as finance
from siliconie.finance.interface.purposes import Purpose
from siliconie.finance.models import Entry
from siliconie.payments.interface import api as payments
from siliconie.payments.interface.providers import Provider, Started
from support import FinanceTestCase


@plugin("till")
class Till(Provider):
    """Mobile money that settles at once, or fails when told to."""

    label = "Till"
    methods = ("mobile_money", "bank")
    payouts = True

    def __init__(self):
        self.answer = "succeeded"

    def collect(self, ctx, charge):
        return Started(provider_ref=f"t-{charge.id[:6]}", status=self.answer)

    def pay_out(self, ctx, payout):
        return Started(provider_ref=f"t-{payout.id[:6]}", status=self.answer)


class Base(FinanceTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.manage("container.update", {"visibility": "public"})

    def manage(self, operation, data=None, token=None):
        return self.call(operation, data or {}, token=token or self.boss_token, container=self.org["id"],
                         audience="manage")

    def accounts(self):
        return {a["code"]: a for a in self.manage("finance.account.list")["items"]}

    def balance(self, code):
        return self.accounts()[code]["balance"]

    def member(self, name, role):
        p, token = self.person(name)
        self.call("container.join", token=token, container=self.org["id"])
        self.grant_command(p, role, self.org["id"])
        return token


class Books(Base):
    def test_a_book_opens_with_the_standard_chart(self):
        self.assertEqual(self.manage("finance.book.show")["currency"], "TZS")
        chart = self.accounts()
        self.assertEqual(list(chart)[:3], ["1000", "1100", "1200"])
        self.assertEqual((chart["4000"]["name"], chart["4000"]["type"], chart["4000"]["balance"]),
                         ("Sales", "income", "0.00"))

    def test_entries_balance_are_numbered_and_never_change_but_can_be_reversed(self):
        a = self.accounts()
        cash, equity = a["1000"]["id"], a["3000"]["id"]
        first = self.manage("finance.entry.post", {"memo": "Owner puts money in", "lines": [
            {"account": cash, "debit": "100000"}, {"account": equity, "credit": "100000"}]})
        self.assertEqual((first["number"], first["total"]), (1, "100000.00"))
        self.assertEqual((self.balance("1000"), self.balance("3000")), ("100000.00", "100000.00"))
        for lines, code in (([{"account": cash, "debit": "5"}, {"account": equity, "credit": "4"}],
                             "entry_unbalanced"),
                            ([{"account": cash, "debit": "5", "credit": "5"}, {"account": equity, "credit": "0"}],
                             "line_one_side"),
                            ([{"account": cash, "debit": "5"}], "too_few_lines"),
                            ([{"account": cash, "debit": "5"}, {"account": "nope", "credit": "5"}],
                             "unknown_account")):
            with self.assertRaises(Invalid) as caught:
                self.manage("finance.entry.post", {"lines": lines})
            self.assertEqual(caught.exception.fields, {"lines": code})
        undo = self.manage("finance.entry.reverse", {"id": first["id"]})
        self.assertEqual((undo["number"], undo["reverses"], undo["memo"]), (2, first["id"], "Reverses entry 1"))
        self.assertEqual(self.balance("1000"), "0.00")
        with self.assertRaises(Conflict):
            self.manage("finance.entry.reverse", {"id": first["id"]})
        with self.assertRaises(Conflict):
            self.manage("finance.entry.reverse", {"id": undo["id"]})

    def test_the_chart_can_grow_but_finances_own_accounts_stay_in_use(self):
        fees = self.manage("finance.account.create", {"code": "4200", "name": "School fees", "type": "income"})
        with self.assertRaises(Conflict):
            self.manage("finance.account.create", {"code": "4200", "name": "Again", "type": "income"})
        with self.assertRaises(Invalid):
            self.manage("finance.account.create", {"code": "42 00", "name": "x", "type": "income"})
        with self.assertRaises(Invalid):
            self.manage("finance.account.create", {"code": "4300", "name": "x", "type": "gains"})
        self.manage("finance.account.update", {"id": fees["id"], "name": "Fees", "active": False})
        with self.assertRaises(Invalid):  # an account no longer in use takes no entries
            self.manage("finance.entry.post", {"lines": [{"account": self.accounts()["1000"]["id"], "debit": "1"},
                                                         {"account": fees["id"], "credit": "1"}]})
        with self.assertRaises(Conflict):
            self.manage("finance.account.update", {"id": self.accounts()["4000"]["id"], "active": False})


class Money(Base):
    def test_cash_recorded_in_and_out_shows_in_the_reports(self):
        a = self.accounts()
        self.manage("finance.money.record_in", {"amount": "50000", "into": a["1000"]["id"],
                                                "source": a["4000"]["id"], "memo": "Bread"})
        self.manage("finance.money.record_out", {"amount": "12000.50", "out_of": a["1000"]["id"],
                                                 "to": a["5000"]["id"], "memo": "Flour"})
        with self.assertRaises(Invalid) as caught:  # money lands in an asset, not in sales
            self.manage("finance.money.record_in", {"amount": "1", "into": a["4000"]["id"],
                                                    "source": a["4000"]["id"]})
        self.assertEqual(caught.exception.fields, {"into": "wrong_account_type"})
        trial = self.manage("finance.report.trial_balance", {})
        self.assertEqual((trial["debit"], trial["credit"], trial["balanced"]), ("62000.50", "62000.50", True))
        summary = self.manage("finance.report.summary", {})
        self.assertEqual((summary["income"], summary["expenses"], summary["net"], summary["assets"]),
                         ("50000.00", "12000.50", "37999.50", "37999.50"))
        ledger = self.manage("finance.report.ledger", {"account": a["1000"]["id"], "limit": 1})
        self.assertEqual((ledger["items"][0]["memo"], ledger["items"][0]["change"]), ("Flour", "-12000.50"))
        self.assertTrue(ledger["next"])

    def test_money_asked_for_through_finance_is_booked_to_its_account_once(self):
        a = self.accounts()
        out = self.manage("finance.money.collect", {"amount": "15000", "phone": "0712345678",
                                                    "account": a["4900"]["id"], "memo": "Hall hire"})
        self.assertEqual((out["payment"]["status"], out["payment"]["purpose"]), ("succeeded", "finance.money"))
        request = self.manage("finance.money.list")["items"][0]
        self.assertEqual(request["status"], "booked")
        entry = self.manage("finance.entry.show", {"id": request["entry"]})
        self.assertEqual([(x["account_code"], x["debit"], x["credit"]) for x in entry["lines"]],
                         [("1100", "15000.00", "0.00"), ("4900", "0.00", "15000.00")])
        self.assertEqual((entry["source"], entry["memo"]), ("payments", "Hall hire"))
        from siliconie.finance.application import booking
        from siliconie.payments.application.events import PaymentSucceeded

        with system_context(self.org["id"]) as ctx:  # an event that comes twice is booked once
            booking.payment_succeeded(ctx, PaymentSucceeded(
                payment=out["payment"]["id"], container=self.org["id"], kind="charge", amount="15000.00",
                currency="TZS", method="mobile_money", provider="till", purpose="finance.money",
                reference=str(request["id"])))
        self.assertEqual(Entry.objects.filter(source="payments").count(), 1)

    def test_payouts_and_refunds_are_booked_and_failures_are_not(self):
        a = self.accounts()
        charge = self.manage("finance.money.collect", {"amount": "20000", "phone": "0712345678",
                                                       "account": a["4000"]["id"]})["payment"]
        self.manage("finance.money.refund", {"payment": charge["id"], "amount": "5000", "memo": "Stale bread"})
        self.manage("finance.money.pay_out", {"amount": "3000", "phone": "0754000111", "name": "Juma",
                                              "account": a["5000"]["id"], "memo": "Delivery"})
        self.till.answer = "failed"
        self.manage("finance.money.pay_out", {"amount": "999", "phone": "0754000111", "account": a["5000"]["id"]})
        self.assertEqual([r["status"] for r in self.manage("finance.money.list")["items"]],
                         ["failed", "booked", "booked", "booked"])
        self.assertEqual((self.balance("1100"), self.balance("4000"), self.balance("4100"), self.balance("5000")),
                         ("12000.00", "20000.00", "-5000.00", "3000.00"))
        summary = self.manage("finance.report.summary", {})
        self.assertEqual((summary["income"], summary["expenses"], summary["net"]), ("15000.00", "3000.00",
                                                                                    "12000.00"))

    def test_other_packages_payments_are_booked_by_purpose(self):
        fees = self.manage("finance.account.create", {"code": "4200", "name": "School fees", "type": "income"})
        self.as_system("kernel.settings.set", {"key": "finance.purpose_accounts", "value": {"school.fee": "4200"}},
                       container=self.org["id"])
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                payments.collect(ctx, "70000", "0712345678", purpose="school.fee", reference="term-1")
                payments.collect(ctx, "500", "0712345678", purpose="shop.order")
                payments.collect(ctx, "10", "0712345678", purpose="shop.order", currency="USD")
        self.settle()
        self.assertEqual((self.balance("4200"), self.balance("4000"), self.balance("1100")),
                         ("70000.00", "500.00", "70500.00"))  # the dollars are not booked in shillings
        self.assertEqual(self.accounts()["4200"]["id"], fees["id"])
        with system_context(self.org["id"]) as ctx:  # a package posts its own entries, once per reference
            cash, sales = finance.account(ctx, "1000"), finance.account(ctx, "4000")
            lines = [{"account": cash["id"], "debit": "200"}, {"account": sales["id"], "credit": "200"}]
            one = finance.post(ctx, lines, "Till", source="shop", reference="order-9")
            self.assertEqual(finance.post(ctx, lines, "Till", source="shop", reference="order-9")["id"], one["id"])

    def test_a_package_can_fix_where_its_payments_go_whatever_the_place_says(self):
        @plugin("test_debts")
        class Debts(Purpose):
            purpose, role = "shop.debt", "receivables"

        self.as_system("kernel.settings.set", {"key": "finance.purpose_accounts", "value": {"shop.debt": "4000"}},
                       container=self.org["id"])
        with registry.use("finance.purpose", Debts()):
            with self.captureOnCommitCallbacks(execute=True):
                with system_context(self.org["id"]) as ctx:
                    paid = payments.collect(ctx, "900", "0712345678", purpose="shop.debt", reference="d-1")
                    self.assertEqual((finance.kept_account(ctx, "receivables")["code"], finance.currency(ctx)),
                                     ("1300", "TZS"))
            self.settle()
            self.assertEqual((self.balance("1300"), self.balance("4000")), ("-900.00", "0.00"))
            with self.captureOnCommitCallbacks(execute=True):
                with system_context(self.org["id"]) as ctx:
                    payments.refund(ctx, paid["id"], "400")
            self.settle()
        self.assertEqual((self.balance("1300"), self.balance("4000"), self.balance("1100")),
                         ("-500.00", "0.00", "500.00"))


class Access(Base):
    def test_roles(self):
        manager = self.member("Neema", "manager")
        accountant = self.member("Baraka", "accountant")
        a = self.accounts()
        with self.assertRaises(Forbidden):
            self.manage("finance.money.pay_out", {"amount": "1", "phone": "0754000111",
                                                  "account": a["5000"]["id"]}, token=manager)
        self.manage("finance.money.collect", {"amount": "1", "phone": "0754000111", "account": a["4000"]["id"]},
                    token=manager)
        with self.assertRaises(Forbidden):
            self.manage("finance.account.create", {"code": "9", "name": "x", "type": "asset"}, token=manager)
        self.manage("finance.account.create", {"code": "9", "name": "x", "type": "asset"}, token=accountant)
        with self.assertRaises(Forbidden):
            self.manage("finance.money.collect", {"amount": "1", "phone": "0754000111",
                                                  "account": a["4000"]["id"]}, token=accountant)
        with self.assertRaises(Forbidden):  # nor anyone without a role here
            self.manage("finance.account.list", token=self.person("Stranger")[1])

    def test_closing_an_account_keeps_the_entries_and_forgets_who_posted_them(self):
        a = self.accounts()
        self.manage("finance.money.record_in", {"amount": "1", "into": a["1000"]["id"], "source": a["4000"]["id"]})
        from siliconie.finance.application import personal

        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, self.boss.id)["entries_posted"]), 1)
            personal.erase(ctx, self.boss.id)
        self.assertEqual(list(Entry.objects.values_list("created_by", flat=True)), [None])
        self.assertEqual(self.balance("1000"), "1.00")


class Layers(LayerTests):
    package = "siliconie.finance"
