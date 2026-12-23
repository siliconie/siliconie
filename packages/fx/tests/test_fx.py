from datetime import timedelta
from decimal import Decimal

from django.test import SimpleTestCase
from django.utils import timezone

from siliconie.fx.domain import rules
from siliconie.fx.interface import api as fx
from siliconie.kernel import Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests

from support import FxTestCase


class Layers(LayerTests):
    package = "siliconie.fx"


class Attacks(AttackTests):
    packages = ["fx"]


class Rules(SimpleTestCase):
    def test_amounts_round_to_the_currency(self):
        self.assertEqual(rules.rounded(Decimal("1234.567"), "UGX"), Decimal("1235"))
        self.assertEqual(rules.rounded(Decimal("1.2345"), "KWD"), Decimal("1.234"))
        self.assertEqual(rules.rounded(Decimal("1.235"), "TZS"), Decimal("1.24"))


class Rates(FxTestCase):
    def setUp(self):
        super().setUp()
        self.staff = self.person("Staff")
        self.grant(self.staff, "super_admin", self.root)
        self.boss, self.shop = self.owner("Boss")
        self.other, self.elsewhere = self.owner("Other")

    def platform(self, operation, data, by=None):
        return self.call(f"fx.platform.{operation}", data, by or self.staff, self.root, audience="platform")

    def test_the_rate_in_force_its_inverse_and_a_place_s_own(self):
        past = timezone.now() - timedelta(days=10)
        self.platform("rate.record", {"base": "usd", "quote": "TZS", "rate": "2500", "effective_at": past.isoformat()})
        self.platform("rate.record", {"base": "USD", "quote": "TZS", "rate": "2700"})
        later = self.platform("rate.record", {"base": "USD", "quote": "TZS", "rate": "9999",
                                              "effective_at": (timezone.now() + timedelta(days=5)).isoformat()})
        self.assertEqual(later["scope"], "platform")
        got = self.call("fx.convert", {"amount": "100", "base": "USD", "quote": "TZS"}, self.boss, self.shop)
        self.assertEqual((got["amount"], got["original"], got["inverted"], got["scope"]),
                         ("270000.00", "100", False, "platform"))
        old = self.call("fx.convert", {"amount": "1", "base": "USD", "quote": "TZS",
                                       "at": (past + timedelta(days=1)).isoformat()}, self.boss, self.shop)
        self.assertEqual(old["amount"], "2500.00")
        back = self.call("fx.convert", {"amount": "5400", "base": "TZS", "quote": "USD"}, self.boss, self.shop)
        self.assertEqual((back["amount"], back["inverted"]), ("2.00", True))

        self.call("fx.rate.record", {"base": "USD", "quote": "TZS", "rate": "2600"}, self.boss, self.shop)
        self.assertEqual(fx.rate(self.id_of(self.shop), "USD", "TZS"), Decimal("2600"))
        self.assertEqual(fx.rate(self.id_of(self.elsewhere), "USD", "TZS"), Decimal("2700"))
        self.assertIsNone(fx.rate(self.id_of(self.shop), "EUR", "TZS"))
        with self.assertRaises(NotFound):
            fx.convert(self.id_of(self.shop), 1, "EUR", "TZS")

    def test_a_place_keeps_and_deletes_only_its_own(self):
        mine = self.call("fx.rate.record", {"base": "KES", "quote": "TZS", "rate": "18.5"}, self.boss, self.shop)
        with self.assertRaises(NotFound):
            self.call("fx.rate.delete", {"id": mine["id"]}, self.other, self.elsewhere)
        self.assertEqual(len(self.call("fx.rate.list", {}, self.other, self.elsewhere)["items"]), 0)
        self.call("fx.rate.delete", {"id": mine["id"]}, self.boss, self.shop)
        self.assertEqual(self.call("fx.rate.list", {}, self.boss, self.shop)["items"], [])

    def test_bad_rates_and_who_may_set_the_platform_s(self):
        for bad in ({"base": "USD", "quote": "USD", "rate": "1"}, {"base": "US", "quote": "TZS", "rate": "1"},
                    {"base": "USD", "quote": "TZS", "rate": "0"}, {"base": "USD", "quote": "TZS", "rate": "-2"}):
            with self.assertRaises(Invalid):
                self.platform("rate.record", bad)
        with self.assertRaises(Forbidden):
            self.platform("rate.record", {"base": "USD", "quote": "TZS", "rate": "2700"}, self.boss)
