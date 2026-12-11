from decimal import Decimal
from uuid import uuid4

from siliconie.kernel import Forbidden, Invalid, NotFound

import test_ledger as tl
from siliconie.payments.domain import fees as f
from siliconie.payments.domain.errors import Rejected


def rule(**values):
    return f.FeeRule(id=uuid4(), **{"direction": "payout", **values})


class Working(tl.LedgerBase):
    def test_the_closest_rule_wins_and_a_fee_stays_within_its_bounds(self):
        place = uuid4()
        rules = [rule(percent=Decimal("1")), rule(provider="azampay", percent=Decimal("2")),
                 rule(provider="azampay", method="bank", percent=Decimal("3")),
                 rule(currency="TZS", percent=Decimal("4")), rule(container_id=place, percent=Decimal("0.5")),
                 rule(direction="collect", percent=Decimal("9"))]

        def percent(provider="selcom", method="mobile_money", currency="USD", where=None):
            return f.closest(rules, "payout", provider, method, currency, where).percent

        self.assertEqual(percent(), Decimal("1"))
        self.assertEqual(percent("azampay"), Decimal("2"))
        self.assertEqual(percent("azampay", "bank", "TZS"), Decimal("3"))  # provider before currency
        self.assertEqual(percent(currency="TZS"), Decimal("4"))
        self.assertEqual(percent("azampay", "bank", "TZS", place), Decimal("0.5"))  # a place's own rate first
        self.assertIsNone(f.closest(rules, "collect", "x", "card", "TZS", None).container_id)
        self.assertIsNone(f.closest([], "payout", "x", "card", "TZS", None))

        r = rule(percent=Decimal("1.5"), flat=Decimal("100"), least=Decimal("500"), most=Decimal("2000"))
        self.assertEqual(f.fee(r, Decimal("10000")), Decimal("500.00"))  # 250 lifted to the least
        self.assertEqual(f.fee(r, Decimal("100000")), Decimal("1600.00"))
        self.assertEqual(f.fee(r, Decimal("1000000")), Decimal("2000.00"))  # capped
        self.assertEqual(f.fee(r, Decimal("300")), Decimal("300"))  # never more than the amount
        self.assertEqual(f.fee(rule(percent=Decimal("1.25")), Decimal("10.10")), Decimal("0.13"))
        self.assertEqual(f.fee(None, Decimal("10")), Decimal("0"))
        for values, field in (({"percent": "101"}, "percent"), ({"flat": "-1"}, "flat"),
                              ({"flat": "0.001"}, "flat"), ({"least": "10", "most": "5"}, "most")):
            with self.assertRaises(Rejected) as refused:
                f.clean(rule(), **{"percent": 0, "flat": 0, "least": None, "most": None, **values})
            self.assertEqual(refused.exception.field, field)


class Charging(tl.LedgerBase):
    def fee(self, **data):
        return self.staff("payments.fee.set", data)

    def fees_held(self):
        items = self.staff("payments.ledger.accounts", {"kind": "fees"})["items"]
        return items[0]["balance"] if items else None

    def test_a_collection_credits_the_place_less_its_fee(self):
        self.fee(direction="collect", percent="2")
        self.fee(direction="collect", provider="fake_pay", percent="1.5", flat="100")
        self.paid("15000")  # not held: no fee
        self.assertIsNone(self.fees_held())
        self.hold()
        p = self.paid("10000")
        self.assertEqual((p["amount"], p["fee"]), ("10000.00", "250.00"))
        self.assertEqual((self.balance(), self.float(), self.fees_held()), ("9750.00", "10000.00", "250.00"))
        self.assertBooksBalance()

    def test_a_payout_sends_what_was_asked_less_its_fee_and_a_failure_gives_the_fee_back(self):
        self.hold()
        self.paid("10000")
        self.fee(direction="payout", method="mobile_money", flat="300")
        quote = self.manage("payments.fee.quote", {"amount": "4000"})
        self.assertEqual((quote["fee"], quote["net"], quote["provider"], quote["payable"]),
                         ("300.00", "3700.00", "fake_pay", True))
        out = self.manage("payments.place.pay_out", {"amount": "4000", "account": "0754000111"})
        self.assertEqual((out["amount"], out["fee"]), ("3700.00", "300.00"))
        self.assertEqual(self.fake.sent[-1][1].amount, Decimal("3700.00"))
        self.assertEqual((self.balance(), self.float(), self.fees_held()), ("6000.00", "6300.00", "300.00"))
        self.callback({"ok": False, "id": out["id"].replace("-", "")})
        self.assertEqual((self.balance(), self.float(), self.fees_held()), ("10000.00", "10000.00", "0.00"))
        with self.assertRaises(Invalid) as refused:
            self.manage("payments.place.pay_out", {"amount": "300", "account": "0754000111"})
        self.assertEqual(refused.exception.fields, {"amount": "fee_exceeds_amount"})
        self.assertFalse(self.manage("payments.fee.quote", {"amount": "300"})["payable"])
        self.assertBooksBalance()

    def test_a_place_may_have_its_own_rate_and_rules_are_replaced_and_removed(self):
        self.hold()
        self.paid("10000")
        broad = self.fee(direction="payout", percent="10")
        own = self.fee(direction="payout", place=self.org["id"], percent="1")
        self.assertEqual(self.manage("payments.fee.quote", {"amount": "1000"})["fee"], "10.00")
        again = self.fee(direction="payout", place=self.org["id"], percent="2")
        self.assertEqual(again["id"], own["id"])
        self.assertEqual(self.manage("payments.fee.quote", {"amount": "1000"})["fee"], "20.00")
        self.assertEqual(len(self.staff("payments.fee.list", {"place": self.org["id"]})["items"]), 1)
        self.staff("payments.fee.remove", {"id": own["id"]})
        self.assertEqual(self.manage("payments.fee.quote", {"amount": "1000"})["fee"], "100.00")
        with self.assertRaises(NotFound):
            self.staff("payments.fee.remove", {"id": own["id"]})
        self.assertEqual([r["id"] for r in self.staff("payments.fee.list")["items"]], [broad["id"]])

    def test_a_charge_held_in_suspense_is_released_less_its_fee(self):
        self.hold()
        self.paid("1000")
        self.fee(direction="collect", percent="60")
        place = self.manage("payments.balance.show")["items"][0]["account"]
        self.staff("payments.ledger.account_status", {"account": place, "status": "frozen"})
        held = self.paid("1000")
        self.staff("payments.ledger.account_status", {"account": place, "status": "active"})
        self.staff("payments.suspense.release", {"payment": held["id"]})
        self.assertEqual((self.balance(), self.fees_held()), ("1400.00", "600.00"))
        self.assertBooksBalance()

    def test_only_platform_staff_set_fees_and_rules_are_checked(self):
        with self.assertRaises(Forbidden):
            self.staff("payments.fee.set", {"direction": "payout"}, token=self.boss_token)
        with self.assertRaises(NotFound):
            self.fee(direction="payout", provider="nobody")
        with self.assertRaises(Invalid):
            self.fee(direction="sideways")
        with self.assertRaises(Invalid):
            self.fee(direction="payout", least="10", most="5")
