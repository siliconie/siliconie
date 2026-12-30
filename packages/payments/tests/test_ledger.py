from decimal import Decimal

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context

import test_payments as tp
from siliconie.payments.application import ledger
from siliconie.payments.domain import ledger as g
from siliconie.payments.domain.errors import Rejected
from siliconie.payments.interface.providers import SUCCEEDED
from siliconie.payments.models import Account, Line, Payment


class LedgerBase(tp.Base):
    def setUp(self):
        super().setUp()
        self.treasurer, self.treasurer_token = self.person("Treasurer")
        self.grant_command(self.treasurer, "treasurer")

    def staff(self, operation, data=None, token=None):
        return self.call(operation, data or {}, token=token or self.treasurer_token, audience="platform")

    def hold(self, held=True):
        return self.staff("payments.custody.set", {"place": self.org["id"], "held": held})

    def paid(self, amount="15000"):
        self.fake.answer = SUCCEEDED
        try:
            return self.collect(amount=amount)
        finally:
            self.fake.answer = "sent"

    def balance(self):
        items = self.manage("payments.balance.show")["items"]
        return items[0]["balance"] if items else None

    def float(self, provider="fake_pay"):
        return self.staff("payments.ledger.accounts", {"kind": "provider", "provider": provider})["items"][0]["holds"]

    def assertBooksBalance(self):
        self.assertTrue(self.staff("payments.ledger.check")["balanced"])


class Custody(LedgerBase):
    def test_without_custody_the_ledger_stays_out_of_it(self):
        self.paid()
        self.assertEqual(self.manage("payments.balance.show"), {"held": False, "items": []})
        self.assertFalse(Account.objects.exists())

    def test_a_charge_credits_the_place_and_the_float_and_the_place_sees_its_statement(self):
        self.hold()
        self.paid("15000")
        p = self.collect(amount="2500")
        self.callback({"ok": True, "id": p["id"].replace("-", "")})
        self.callback({"ok": True, "id": p["id"].replace("-", "")})  # a second answer posts nothing more
        shown = self.manage("payments.balance.show")
        self.assertTrue(shown["held"])
        self.assertEqual((shown["items"][0]["currency"], shown["items"][0]["balance"]), ("TZS", "17500.00"))
        self.assertEqual(self.float(), "17500.00")
        lines = self.manage("payments.balance.statement", {})["items"]
        self.assertEqual([(x["kind"], x["amount"], x["balance_after"]) for x in lines],
                         [("payment", "2500.00", "17500.00"), ("payment", "15000.00", "15000.00")])
        page = self.manage("payments.balance.statement", {"limit": 1})
        self.assertEqual(len(page["items"]), 1)
        rest = self.manage("payments.balance.statement", {"limit": 1, "cursor": page["next"]})
        self.assertEqual(rest["items"][0]["amount"], "15000.00")
        self.assertBooksBalance()

    def test_a_payout_draws_on_the_balance_and_comes_back_if_it_fails(self):
        self.hold()
        self.paid("10000")
        with self.assertRaises(Invalid) as refused:
            self.manage("payments.place.pay_out", {"amount": "10000.01", "account": "0754000111"})
        self.assertEqual(refused.exception.fields, {"amount": "insufficient_balance"})
        self.assertEqual((len(self.fake.sent), Payment.objects.filter(kind="payout").count()), (1, 0))

        out = self.manage("payments.place.pay_out", {"amount": "4000", "account": "0754000111"})
        self.assertEqual((out["status"], self.balance(), self.float()), ("sent", "6000.00", "6000.00"))
        self.callback({"ok": False, "id": out["id"].replace("-", ""), "why": "Wallet closed"})
        self.assertEqual((self.balance(), self.float()), ("10000.00", "10000.00"))
        self.callback({"ok": False, "id": out["id"].replace("-", "")})  # nothing comes back twice
        self.assertEqual(self.balance(), "10000.00")

        out = self.manage("payments.place.pay_out", {"amount": "3000", "account": "0754000111"})
        self.callback({"ok": True, "id": out["id"].replace("-", "")})
        self.assertEqual((self.balance(), self.float()), ("7000.00", "7000.00"))
        self.assertBooksBalance()

    def test_a_refund_draws_on_the_balance_too(self):
        self.hold()
        charge = self.paid("8000")
        r = self.manage("payments.place.refund", {"id": charge["id"], "amount": "3000"})
        self.assertEqual((r["kind"], self.balance()), ("refund", "5000.00"))
        self.callback({"ok": True, "id": r["id"].replace("-", "")})
        self.assertEqual(self.balance(), "5000.00")
        self.assertBooksBalance()

    def test_float_must_be_there_to_pay_out(self):
        self.hold()
        self.paid("10000")
        self.staff("payments.float.withdraw", {"provider": "fake_pay", "amount": "9000", "reference": "SET-1"})
        with self.assertRaises(Invalid) as refused:
            self.manage("payments.place.pay_out", {"amount": "2000", "account": "0754000111"})
        self.assertEqual(refused.exception.fields, {"amount": "insufficient_float"})
        self.staff("payments.float.fund", {"provider": "fake_pay", "amount": "5000", "reference": "DEP-1"})
        self.manage("payments.place.pay_out", {"amount": "2000", "account": "0754000111"})
        self.assertEqual((self.balance(), self.float()), ("8000.00", "4000.00"))
        treasury = self.staff("payments.ledger.accounts", {"kind": "treasury"})["items"][0]
        self.assertEqual(treasury["holds"], "4000.00")  # 9000 settled to the bank, 5000 back out of it
        self.assertBooksBalance()

    def test_stopping_custody_keeps_the_balance(self):
        self.hold()
        self.paid("1000")
        self.hold(False)
        self.paid("500")
        self.assertEqual(self.manage("payments.balance.show")["held"], False)
        self.assertEqual(self.balance(), "1000.00")
        self.assertEqual(self.staff("payments.custody.list")["items"], [])


class Adjust(LedgerBase):
    def test_staff_put_money_on_a_balance_and_take_it_off_with_a_reason_and_it_is_told(self):
        from siliconie.kernel.models import OutboxEvent

        place = self.org["id"]
        with self.assertRaises(Conflict):  # not held
            self.staff("payments.balance.adjust", {"place": place, "amount": "5000", "reason": "Goodwill"})
        self.hold()
        up = self.staff("payments.balance.adjust", {"place": place, "amount": "5000", "reason": "Goodwill credit",
                                                   "reference": "adj-1"})
        self.assertEqual((up["balance"], up["kind"]), ("5000.00", "adjust"))
        again = self.staff("payments.balance.adjust", {"place": place, "amount": "5000", "reason": "Goodwill credit",
                                                      "reference": "adj-1"})
        self.assertEqual(again["id"], up["id"])  # once per reference
        down = self.staff("payments.balance.adjust", {"place": place, "amount": "-1500.50", "reason": "Fee owed"})
        self.assertEqual((down["balance"], self.balance()), ("3499.50", "3499.50"))
        with self.assertRaises(Invalid):  # below zero
            self.staff("payments.balance.adjust", {"place": place, "amount": "-9999", "reason": "Too much"})
        with self.assertRaises(Invalid):
            self.staff("payments.balance.adjust", {"place": place, "amount": "100", "reason": ""})
        with self.assertRaises(Invalid):
            self.staff("payments.balance.adjust", {"place": place, "amount": "0", "reason": "Nothing"})
        with self.assertRaises(Forbidden):
            self.call("payments.balance.adjust", {"place": place, "amount": "1", "reason": "Me"},
                      token=self.boss_token, audience="platform")
        told = [e.payload for e in OutboxEvent.objects.filter(name="payments.balance.adjusted").order_by("created_at")]
        self.assertEqual([(e["amount"], e["balance"], e["reason"]) for e in told],
                         [("5000.00", "5000.00", "Goodwill credit"), ("-1500.50", "3499.50", "Fee owed")])
        self.assertBooksBalance()


class Opening(LedgerBase):
    def test_a_balance_from_another_system_is_held_at_its_provider_once_per_reference(self):
        from uuid import UUID

        from siliconie.payments.interface import api as payments

        place = UUID(self.org["id"])
        with system_context(self.root.id) as ctx:
            with self.assertRaises(Conflict):  # not held yet
                payments.open_balance(ctx, place, "fake_pay", "TZS", "12500.50", "old-user-7")
            payments.hold_money_of(ctx, place)
            first = payments.open_balance(ctx, place, "fake_pay", "TZS", "12500.50", "old-user-7")
            again = payments.open_balance(ctx, place, "fake_pay", "TZS", "12500.50", "old-user-7")
            with self.assertRaises(NotFound):
                payments.open_balance(ctx, place, "nobody", "TZS", "1", "old-user-8")
        self.assertEqual(first, again)
        self.assertEqual(self.balance(), "12500.50")
        self.assertEqual(self.float(), "12500.50")
        self.paid("1000")  # later payments add to it
        self.assertEqual(self.balance(), "13500.50")
        self.assertBooksBalance()

    def test_a_balance_brought_again_replaces_the_one_brought_before(self):
        from uuid import UUID

        from siliconie.payments.interface import api as payments

        place = UUID(self.org["id"])
        with system_context(self.root.id) as ctx:
            payments.hold_money_of(ctx, place)
            payments.open_balance(ctx, place, "fake_pay", "TZS", "12500.50", "old-user-7")
            payments.restate_balance(ctx, place, "fake_pay", "TZS", "9000", "old-user-7-m2", "old-user-7")
            again = payments.restate_balance(ctx, place, "fake_pay", "TZS", "9000", "old-user-7-m2", "old-user-7")
        self.assertIsNotNone(again)  # a second run changes nothing
        self.assertEqual((self.balance(), self.float()), ("9000.00", "9000.00"))
        with system_context(self.root.id) as ctx:  # brought again with nothing left
            self.assertIsNone(payments.restate_balance(ctx, place, "fake_pay", "TZS", "0", "old-user-7-m3",
                                                       "old-user-7-m2"))
        self.assertEqual(self.balance(), "0.00")
        self.assertBooksBalance()

    def test_a_payout_staff_made_by_hand_leaves_the_escrow_and_keeps_its_fee(self):
        from uuid import UUID

        from siliconie.payments.interface import api as payments

        place = UUID(self.org["id"])
        with system_context(self.root.id) as ctx:
            payments.hold_money_of(ctx, place)
            payments.open_balance(ctx, place, "fake_pay", "TZS", "100000", "old-user-9")
        with system_context(place) as ctx:
            payments.put_aside(ctx, "legacy.payout:5", "TZS", "40000", "5")
            with self.assertRaises(Invalid):  # more than was set aside
                payments.paid_by_hand(ctx, "legacy.payout:5", "TZS", "40001", "0", "fake_pay", "5b")
            first = payments.paid_by_hand(ctx, "legacy.payout:5", "TZS", "40000", "2400", "fake_pay", "5")
            again = payments.paid_by_hand(ctx, "legacy.payout:5", "TZS", "40000", "2400", "fake_pay", "5")
        self.assertEqual(first, again)
        self.assertEqual(self.balance(), "60000.00")
        self.assertEqual(self.float(), "62400.00")  # 37,600 left the provider; the fee stays, as SonicPesa's
        self.assertBooksBalance()


class Float(LedgerBase):
    def test_float_is_recorded_once_per_reference_and_moves_between_providers(self):
        first = self.staff("payments.float.fund", {"provider": "fake_pay", "amount": "50000", "reference": "DEP-9"})
        again = self.staff("payments.float.fund", {"provider": "fake_pay", "amount": "50000", "reference": "DEP-9"})
        self.assertEqual(first["id"], again["id"])
        with self.assertRaises(Conflict):
            self.staff("payments.float.fund", {"provider": "fake_pay", "amount": "1", "reference": "DEP-9"})
        with self.assertRaises(NotFound):
            self.staff("payments.float.fund", {"provider": "nobody", "amount": "1", "reference": "DEP-10"})
        self.staff("payments.float.move", {"source": "fake_pay", "target": "card_co", "amount": "20000",
                                           "reference": "MV-1"})
        self.assertEqual((self.float("fake_pay"), self.float("card_co")), ("30000.00", "20000.00"))
        with self.assertRaises(Invalid):
            self.staff("payments.float.move", {"source": "card_co", "target": "fake_pay", "amount": "20000.01",
                                               "reference": "MV-2"})
        with self.assertRaises(Conflict):
            self.staff("payments.float.move", {"source": "card_co", "target": "card_co", "amount": "1",
                                               "reference": "MV-3"})
        self.assertBooksBalance()

    def test_staff_postings_can_be_reversed_once_and_payments_postings_not(self):
        posting = self.staff("payments.float.fund", {"provider": "fake_pay", "amount": "700", "reference": "D-1"})
        back = self.staff("payments.ledger.reverse", {"posting": posting["id"]})
        self.assertEqual((back["kind"], back["reverses"]), ("reversal", posting["id"]))
        self.assertEqual(self.float(), "0.00")
        with self.assertRaises(Conflict):
            self.staff("payments.ledger.reverse", {"posting": posting["id"]})
        self.hold()
        p = self.paid("100")
        payment_posting = self.staff("payments.ledger.postings", {"payment": p["id"]})["items"][0]
        with self.assertRaises(Conflict):
            self.staff("payments.ledger.reverse", {"posting": payment_posting["id"]})
        self.assertBooksBalance()

    def test_transfers_move_money_between_balances_the_platform_keeps(self):
        self.hold()
        self.paid("1000")
        place = self.manage("payments.balance.show")["items"][0]["account"]
        with system_context(self.root.id) as ctx:
            fees = ledger.platform(ctx, g.FEES, "TZS").id
            provider = ledger.at_provider(ctx, "fake_pay", "TZS").id
        self.staff("payments.ledger.transfer", {"source": place, "target": str(fees), "amount": "30",
                                                "reference": "FEE-1"})
        self.assertEqual(self.balance(), "970.00")
        with self.assertRaises(Conflict):
            self.staff("payments.ledger.transfer", {"source": place, "target": str(provider), "amount": "1",
                                                    "reference": "FEE-2"})
        with self.assertRaises(Invalid):
            self.staff("payments.ledger.transfer", {"source": str(fees), "target": place, "amount": "31",
                                                    "reference": "FEE-3"})
        statement = self.staff("payments.ledger.statement", {"account": str(fees)})["items"]
        self.assertEqual([(x["kind"], x["amount"]) for x in statement], [("transfer", "30.00")])


class Suspense(LedgerBase):
    def test_a_frozen_balance_sends_charges_to_suspense_until_released(self):
        self.hold()
        self.paid("1000")
        place = self.manage("payments.balance.show")["items"][0]["account"]
        self.staff("payments.ledger.account_status", {"account": place, "status": "frozen"})
        with self.assertRaises(Invalid):
            self.manage("payments.place.pay_out", {"amount": "10", "account": "0754000111"})
        held = self.paid("400")
        self.assertEqual(self.balance(), "1000.00")
        suspense = self.staff("payments.ledger.accounts", {"kind": "suspense"})["items"][0]
        self.assertEqual(suspense["balance"], "400.00")
        with self.assertRaises(Invalid):
            self.staff("payments.suspense.release", {"payment": held["id"]})  # still frozen
        self.staff("payments.ledger.account_status", {"account": place, "status": "active"})
        self.staff("payments.suspense.release", {"payment": held["id"]})
        self.staff("payments.suspense.release", {"payment": held["id"]})  # once only
        self.assertEqual(self.balance(), "1400.00")
        with self.assertRaises(Conflict):
            self.staff("payments.ledger.account_status", {"account": place, "status": "closed"})
        self.assertBooksBalance()


class Access(LedgerBase):
    def test_only_platform_staff_run_the_ledger_and_managers_see_the_balance(self):
        with self.assertRaises(Forbidden):
            self.staff("payments.custody.set", {"place": self.org["id"]}, token=self.boss_token)
        with self.assertRaises(NotFound):
            self.staff("payments.custody.set", {"place": self.root.id.hex[:-4] + "ffff"})
        helper, helper_token = self.person("Neema")
        self.call("container.join", token=helper_token, container=self.org["id"])
        self.grant_command(helper, "manager", self.org["id"])
        self.hold()
        self.assertTrue(self.manage("payments.balance.show", token=helper_token)["held"])


class Rules(LedgerBase):
    def test_postings_balance_in_one_currency_and_balances_keep_their_limits(self):
        with system_context(self.root.id) as ctx:
            a, b = ledger.held(self.root.id, "TZS"), ledger.platform(ctx, g.TREASURY, "TZS")
            usd = ledger.platform(ctx, g.TREASURY, "USD")
        for lines, code in (([(a, Decimal("5")), (b, Decimal("-4"))], "unbalanced_posting"),
                            ([(a, Decimal("5")), (usd, Decimal("-5"))], "currency_mismatch"),
                            ([(a, Decimal("5"))], "invalid_amount")):
            with self.assertRaises(Rejected) as refused:
                g.check_lines(lines, "TZS")
            self.assertEqual(refused.exception.code, code)
        with self.assertRaises(Rejected):
            g.check_movement(a, Decimal("-1"))
        self.assertEqual(g.check_movement(b, Decimal("-1")), Decimal("-1"))

    def test_the_check_finds_books_that_do_not_add_up(self):
        self.hold()
        self.paid("100")
        Account.objects.filter(kind="held").update(balance=Decimal("101"))
        Line.objects.filter(amount__lt=0).update(amount=Decimal("-99"))
        out = self.staff("payments.ledger.check")
        self.assertFalse(out["balanced"])
        self.assertEqual((len(out["unbalanced_postings"]), len(out["drifted_accounts"])), (1, 2))
