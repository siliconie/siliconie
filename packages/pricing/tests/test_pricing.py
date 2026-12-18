from decimal import Decimal

from siliconie.kernel import Invalid, NotFound
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.pricing.interface import api as pricing
from siliconie.pricing.interface.manage import KEEP, READ

DELIVERY = "logistics.delivery"
MERU = {"region": "Arusha", "district": "Meru"}


class Layers(LayerTests):
    package = "siliconie.pricing"


class Attacks(AttackTests):
    packages = ["pricing"]


class Pricing(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, self.place)

    def op(self, operation, data=None, place=None):
        return self.call(operation, data, token=self.token, container=place or self.place).data

    def id(self, shown):
        from uuid import UUID

        return UUID(str(shown["id"]))

    def rate(self, **given):
        return self.op("pricing.rate.create", {"service": DELIVERY, "name": "Arusha",
                                               "area": {"regions": ["Arusha"]}, "base": "3000", **given})

    def test_a_rate_charges_base_weight_distance_and_surcharges(self):
        self.rate(per_kg="500", per_km="100", surcharges=[{"label": "Fragile", "amount": "1000"},
                                                          {"label": "Night", "percent": "10"}])
        q = self.op("pricing.quote", {"service": DELIVERY, "to": MERU, "weight_grams": 2100, "distance_km": 12.34})
        # 3000 + 3 kg begun x 500 + 12.3 km x 100 = 5730; + 1000; + 10% of 5730 = 573
        self.assertEqual(q["fee"], "7303.00")
        self.assertEqual([x["label"] for x in q["lines"]], ["base", "weight", "distance", "Fragile", "Night"])

    def test_optional_surcharges_are_extras_charged_only_when_asked_for(self):
        self.rate(surcharges=[{"label": "Fuel", "amount": "200"},
                              {"label": "Fragile", "amount": "1000", "optional": True},
                              {"label": "Express", "percent": "50", "optional": True}])
        plain = self.op("pricing.quote", {"service": DELIVERY, "to": MERU})
        self.assertEqual((plain["fee"], plain["extras"], plain["chosen"]), ("3200.00", ["Fragile", "Express"], []))
        both = self.op("pricing.quote", {"service": DELIVERY, "to": MERU, "extras": ["fragile", "Express"]})
        # 3000 + 200 fuel + 1000 fragile + 50% of 3000 express
        self.assertEqual((both["fee"], both["chosen"]), ("5700.00", ["Fragile", "Express"]))
        with self.assertRaises(Invalid) as caught:
            self.op("pricing.quote", {"service": DELIVERY, "to": MERU, "extras": ["Helicopter"]})
        self.assertEqual(caught.exception.fields, {"extras": "extra_not_offered"})
        with self.assertRaises(Invalid):
            self.rate(name="Twice", surcharges=[{"label": "A", "amount": "1"}, {"label": "a", "amount": "2"}])

    def test_a_minimum_and_free_above_an_amount(self):
        self.rate(base="500", minimum="2000", free_over="100000")
        q = pricing.quote(self.place.id, DELIVERY, MERU)
        self.assertEqual((q["fee"], q["lines"][-1]["label"]), (Decimal("2000.00"), "minimum"))
        self.assertEqual(pricing.quote(self.place.id, DELIVERY, MERU, value=Decimal("100000"))["fee"], 0)

    def test_the_closest_fit_wins_then_the_cheapest(self):
        self.rate(name="Region", base="2000")
        meru = self.rate(name="Meru", base="5000", area={"regions": ["Arusha"], "districts": ["Meru"]})
        self.rate(name="Meru cheap", base="4000", area={"regions": ["Arusha"], "districts": ["Meru"]},
                  currency="USD")
        self.assertEqual(pricing.quote(self.place.id, DELIVERY, MERU, currency="TZS")["rate"], self.id(meru))
        self.assertEqual(pricing.quote(self.place.id, DELIVERY, {"region": "Arusha", "district": "Karatu"})["name"],
                         "Region")
        near = self.rate(name="Town", base="9000", area={"centre": {"lat": -3.37, "lng": 36.68}, "radius_km": 5})
        here = {**MERU, "lat": -3.38, "lng": 36.69}
        self.assertEqual(pricing.quote(self.place.id, DELIVERY, here)["rate"], self.id(near))
        self.assertIsNone(pricing.quote(self.place.id, DELIVERY, {"region": "Mwanza"}))
        self.assertIsNone(pricing.quote(self.place.id, "rides.trip", MERU))
        self.op("pricing.rate.update", {"id": str(near["id"]), "active": False})
        self.assertEqual(pricing.quote(self.place.id, DELIVERY, here, currency="TZS")["name"], "Meru")
        self.assertFalse(self.op("pricing.quote", {"service": DELIVERY, "to": {"region": "Mwanza"}})["found"])

    def test_wrong_values_are_refused(self):
        for given in ({"base": "-1"}, {"service": "Delivery"}, {"area": {"regions": []}}, {"currency": "TZ"},
                      {"surcharges": [{"label": "x", "amount": "1", "percent": "1"}]}, {"eta_days": 365},
                      {"name": ""}):
            with self.assertRaises(Invalid):
                self.rate(**given)

    def test_another_places_rates_cannot_be_reached(self):
        r = self.rate()
        elsewhere = self.directory.add()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, elsewhere)
        self.assertEqual(self.op("pricing.rate.list", place=elsewhere), [])
        for op, data in (("pricing.rate.update", {"id": str(r["id"]), "base": "1"}),
                         ("pricing.rate.remove", {"id": str(r["id"])})):
            with self.assertRaises(NotFound):
                self.op(op, data, place=elsewhere)
        self.op("pricing.rate.remove", {"id": str(r["id"])})
        self.assertEqual(pricing.of_place(self.place.id), [])
