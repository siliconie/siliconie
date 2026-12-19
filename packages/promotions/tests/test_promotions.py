import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, plugin, registry
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import LayerTests

from siliconie.commerce.application.ports import Shipping
from siliconie.promotions.domain import entities as e
from siliconie.promotions.domain import rules
from siliconie.promotions.domain.errors import Refused
from support import CommerceTestCase

D = Decimal
NOW = timezone.now()


class Layers(LayerTests):
    package = "siliconie.promotions"


def promo(**extra):
    base = {"id": uuid4(), "container_id": uuid4(), "kind": e.SALE, "benefit": e.PERCENT, "created_by": uuid4(),
            "currency": "TZS"}
    return e.Promotion(**{**base, **extra})


def line(key, price, quantity="1", item="i", categories=()):
    return rules.Line(key=key, item=item, categories=list(categories), quantity=D(quantity), unit_price=D(price))


class Pricing(SimpleTestCase):
    def test_each_line_takes_its_best_sale_only_where_it_applies(self):
        ten = promo(value=D("10"))
        shoes = promo(benefit=e.AMOUNT, value=D("3000"), scope=e.CATEGORIES, targets=["shoes"])
        found = rules.price([ten, shoes], [line("a", "20000", categories=["shoes"]), line("b", "5000")], "TZS", NOW)
        self.assertEqual(found.unit_price, {"a": D("17000"), "b": D("4500.00")})
        self.assertEqual(found.sale_label["a"], "TZS 3,000 off")
        later = promo(value=D("50"), starts_at=NOW + timedelta(days=1))
        self.assertEqual(rules.price([later], [line("a", "100")], "TZS", NOW).unit_price, {})

    def test_bundles_take_the_dearest_units_first_and_a_code_takes_its_part_of_the_rest(self):
        three = promo(benefit=e.BUNDLE, bundle_quantity=3, bundle_price=D("2500"))
        code = promo(kind=e.CODE, code="SAVE10", value=D("10"))
        lines = [line("a", "1000", "2"), line("b", "900", "2")]
        found = rules.price([three, code], lines, "TZS", NOW, code="save10")
        # 1000 + 1000 + 900 for 2500 saves 400; the 900 left, and the rest, lose 10% of 3400.
        self.assertEqual(found.total_discount(), D("400") + D("340.00"))
        self.assertEqual(found.notes, ["3 for TZS 2,500", "Code SAVE10"])
        self.assertEqual(sum(found.applied.values(), D(0)), found.total_discount())

    def test_a_code_is_refused_when_it_cannot_be_used(self):
        code = promo(kind=e.CODE, code="BIG", benefit=e.AMOUNT, value=D("1000"), min_subtotal=D("10000"),
                     max_per_person=1)
        for given, why in (("NOPE", "promotion_code_unknown"), ("BIG", "promotion_code_minimum")):
            with self.assertRaises(Refused) as caught:
                rules.price([code], [line("a", "5000")], "TZS", NOW, code=given)
            self.assertEqual(caught.exception.code, why)
        with self.assertRaises(Refused) as caught:
            rules.price([code], [line("a", "20000")], "TZS", NOW, code="BIG", used={code.id: 1})
        self.assertEqual(caught.exception.code, "promotion_code_used")
        code.ends_at = NOW - timedelta(minutes=1)
        with self.assertRaises(Refused) as caught:
            rules.price([code], [line("a", "20000")], "TZS", NOW, code="BIG")
        self.assertEqual(caught.exception.code, "promotion_code_ended")

    def test_free_delivery_comes_once_what_it_covers_reaches_its_minimum(self):
        free = promo(benefit=e.FREE_DELIVERY, min_subtotal=D("10000"))
        self.assertFalse(rules.price([free], [line("a", "9000")], "TZS", NOW).free_delivery)
        found = rules.price([free], [line("a", "5000", "2")], "TZS", NOW)
        self.assertTrue(found.free_delivery)
        self.assertEqual(found.deals["a"], ["Free delivery over TZS 10,000"])


class Courier(Shipping):
    def quote(self, place, address, weight_grams, value, currency):
        return {"fee": Decimal("3000"), "eta_days": 1}

    def ship(self, there, order):
        return {"shipment": "S1", "tracking_code": "T1"}

    def cancel(self, there, shipment_id):
        return True


class Shop(CommerceTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")
        self.juma, self.juma_token = self.person("Juma")

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def as_(self, token, operation, data=None):
        return self.call(operation, data, token=token)

    def item(self, title="Soda", price="1000", **extra):
        made = self.manage("inventory.item.create", {"title": title, "base_price": price, "tracked": True,
                                                     "opening": "20", **extra})
        return self.manage("inventory.item.publish", {"id": made["id"]})

    def add(self, token, item, quantity="1"):
        return self.as_(token, "commerce.cart.add", {"variant": item["variants"][0]["id"], "quantity": quantity})

    def promotion(self, **given):
        return self.manage("promotions.promotion.create", {"currency": "TZS", **given})

    def test_a_sale_lowers_prices_in_the_cart_on_the_order_and_on_its_invoice(self):
        soda, bread = self.item(), self.item("Bread", "2500")
        sale = self.promotion(name="Soda week", benefit="percent", value="20", scope="items", targets=[soda["id"]])
        self.assertEqual(sale["status"], "live")
        shown = self.call("commerce.prices", {"offers": [{"offer": soda["variants"][0]["id"]},
                                                         {"offer": bread["variants"][0]["id"]}]})["offers"]
        self.assertEqual((shown[soda["variants"][0]["id"]]["sale_price"], shown[soda["variants"][0]["id"]]["label"]),
                         ("800.00", "Soda week"))
        self.assertIsNone(shown[bread["variants"][0]["id"]]["sale_price"])
        cards = self.call("commerce.prices", {"items": [{"item": soda["id"]}, {"item": bread["id"]}]})
        self.assertEqual(cards["offers"], {})
        self.assertEqual((cards["items"][soda["id"]]["sale_price"], cards["items"][soda["id"]]["price"],
                          cards["items"][soda["id"]]["label"]), ("800.00", "1000.00", "Soda week"))
        self.assertEqual((cards["items"][bread["id"]]["sale_price"], cards["items"][bread["id"]]["price"]),
                         (None, "2500.00"))
        self.add(self.asha_token, soda, "2")
        cart = self.add(self.asha_token, bread)["places"][0]
        lines = {x["title"]: x for x in cart["lines"]}
        self.assertEqual((lines["Soda"]["unit_price"], lines["Soda"]["list_price"]), ("800.00", "1000.00"))
        self.assertEqual((cart["subtotal"], cart["total"]), ("4100.00", "4100.00"))
        order = self.as_(self.asha_token, "commerce.checkout", {"key": "k1"})["orders"][0]
        self.assertEqual(order["total"], "4100.00")
        sold = {x["title"]: x for x in order["lines"]}
        self.assertEqual((sold["Soda"]["promotion"], sold["Soda"]["list_price"]), ("Soda week", "1000.00"))
        bill = self.manage("billing.invoice.show", {"id": order["invoice"]})
        self.assertEqual(bill["total"], "4100.00")
        used = self.manage("promotions.promotion.show", {"id": sale["id"]})
        self.assertEqual(used["uses"], 1)
        with self.assertRaises(Conflict):
            self.manage("promotions.promotion.delete", {"id": sale["id"]})
        self.manage("promotions.promotion.end", {"id": sale["id"]})
        self.assertEqual(self.call("promotions.deals", {"place": self.org["id"]})["deals"], [])

    def test_a_code_with_one_use_is_taken_by_the_first_order_and_given_back_when_it_is_cancelled(self):
        soda = self.item()
        code = self.promotion(kind="code", code="welcome", benefit="amount", value="500", max_uses=1)
        self.assertEqual(code["code"], "WELCOME")
        self.add(self.asha_token, soda, "3")
        place = self.org["id"]
        cart = self.as_(self.asha_token, "commerce.cart.show", {"codes": {place: "nope"}})["places"][0]
        self.assertEqual((cart["code_error"], cart["total"]), ("promotion_code_unknown", "3000.00"))
        cart = self.as_(self.asha_token, "commerce.cart.show", {"codes": {place: "welcome"}})["places"][0]
        self.assertEqual((cart["discount"], cart["total"], cart["discount_note"]), ("500.00", "2500.00",
                                                                                      "Code WELCOME"))
        order = self.as_(self.asha_token, "commerce.checkout", {"key": "a1", "codes": {place: "welcome"}})["orders"][0]
        self.assertEqual((order["discount"], order["total"]), ("500.00", "2500.00"))
        bill = self.manage("billing.invoice.show", {"id": order["invoice"]})
        self.assertEqual((bill["discount"], bill["discount_note"], bill["total"]), ("500.00", "Code WELCOME",
                                                                                    "2500.00"))
        self.add(self.juma_token, soda)
        with self.assertRaises(Conflict) as caught:
            self.as_(self.juma_token, "commerce.checkout", {"key": "j1", "codes": {place: "WELCOME"}})
        self.assertEqual(caught.exception.code, "promotion_code_used_up")
        self.as_(self.asha_token, "commerce.order.cancel", {"id": order["id"]})
        self.assertEqual(self.manage("promotions.promotion.show", {"id": code["id"]})["uses"], 0)
        again = self.as_(self.juma_token, "commerce.checkout", {"key": "j2", "codes": {place: "WELCOME"}})
        self.assertEqual(again["orders"][0]["total"], "500.00")

    def test_a_bundle_and_free_delivery_are_taken_off_by_themselves(self):
        soda = self.item(details={"weight_grams": 500})
        self.promotion(name="3 sodas", benefit="bundle", bundle_quantity=3, bundle_price="2500")
        self.promotion(benefit="free_delivery", min_subtotal="2000")
        with registry.use("commerce.shipping", plugin("test_courier")(Courier)()):
            self.add(self.asha_token, soda, "4")
            address = {"region": "Dar es Salaam", "district": "Kinondoni", "street": "Mwai Kibaki Rd"}
            quote = self.as_(self.asha_token, "commerce.delivery.quote", {"place": self.org["id"],
                                                                          "address": address})
            self.assertEqual((quote["fee"], quote["free_delivery"]), ("0.00", True))
            order = self.as_(self.asha_token, "commerce.checkout", {"key": "d1", "deliveries": {self.org["id"]: {
                "method": "delivery", "address": address, "phone": "+255700000001"}}})["orders"][0]
        self.assertEqual((order["discount"], order["shipping_fee"], order["total"]), ("500.00", "0.00",
                                                                                      "3500.00"))
        self.assertEqual(order["discount_note"], "3 sodas")

    def test_promotions_need_whole_rules_and_a_code_once_per_place(self):
        for bad in ({"benefit": "percent", "value": "120"}, {"kind": "code", "benefit": "amount", "value": "5"},
                    {"benefit": "bundle", "bundle_quantity": 1, "bundle_price": "100"},
                    {"benefit": "amount", "value": "5", "currency": ""},
                    {"benefit": "percent", "value": "5", "scope": "items"}):
            with self.assertRaises(Invalid):
                self.manage("promotions.promotion.create", {"currency": "TZS", **bad})
        self.promotion(kind="code", code="ONE", benefit="percent", value="5")
        with self.assertRaises(Conflict):
            self.promotion(kind="code", code="one", benefit="percent", value="10")
        with self.assertRaises(Exception):
            self.call("promotions.promotion.list", {}, token=self.asha_token, container=self.org["id"],
                      audience="manage")

    def test_what_a_person_used_is_exported_and_forgotten(self):
        soda = self.item()
        self.promotion(kind="code", code="HEY", benefit="amount", value="100")
        self.add(self.asha_token, soda)
        self.as_(self.asha_token, "commerce.checkout", {"key": "p1", "codes": {self.org["id"]: "HEY"}})
        kept = next(x for x in personal_data.all() if x.name == "promotions.used")  # as the kernel calls it
        here = self.ctx(self.asha, self.org["id"])
        self.assertEqual(len(kept.export(here, self.asha.id)["used"]), 1)
        self.assertEqual(int(kept.erase(here, self.asha.id)), 1)
        self.assertEqual(kept.export(here, self.asha.id)["used"], [])
