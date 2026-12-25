from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import KitchenTestCase


class Layers(LayerTests):
    package = "siliconie.kitchen"


class Attacks(AttackTests):
    packages = ["kitchen"]


class Cooking(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.cafe = self.owner("Mama")
        self.waiter, self.cook = self.person("Juma"), self.person("Neema")
        for p, role in ((self.waiter, "waiter"), (self.cook, "cook")):
            self.join(p, self.cafe)
            self.grant(p, role, self.cafe)
        self.pilau = self.call("recipes.recipe.set", {
            "name": "Pilau", "portions": 10, "price": "6000",
            "lines": [{"name": "Rice", "quantity": "2", "unit_cost": "3200"},
                      {"name": "Beef", "quantity": "1.5", "unit_cost": "12000"},
                      {"name": "Spices", "quantity": "1", "unit_cost": "1600"}]}, self.boss, self.cafe)
        self.chai = self.call("recipes.recipe.set", {"name": "Chai", "price": "1000",
                                                     "lines": [{"name": "Tea", "unit_cost": "300"}]},
                              self.boss, self.cafe)

    def as_(self, who, op, data):
        return self.call(f"kitchen.{op}", data, who, self.cafe)

    def test_an_order_from_the_table_to_served_and_the_day(self):
        lines = [{"recipe": self.pilau["id"], "quantity": 2, "note": "No onions"}, {"recipe": self.chai["id"]}]
        o = self.as_(self.waiter, "order.take", {"lines": lines, "label": "Table 4", "reference": "till-1-0001"})
        self.assertEqual((o["number"], o["total"], o["status"]), (1, "13000.00", "new"))
        self.assertEqual(self.as_(self.waiter, "order.take", {"lines": lines, "reference": "till-1-0001"})["id"],
                         o["id"])
        self.assertEqual([x["number"] for x in self.as_(self.cook, "board", {})["new"]], [1])
        with self.assertRaises(Forbidden):  # waiters don't cook
            self.as_(self.waiter, "order.move", {"id": o["id"], "to": "preparing"})
        self.as_(self.cook, "order.move", {"id": o["id"], "to": "preparing"})
        self.as_(self.cook, "order.move", {"id": o["id"], "to": "ready"})
        self.assertTrue(Notification.objects.filter(recipient_id=self.waiter.id,
                                                    title="Order 1 is ready Table 4").exists())
        with self.assertRaises(Conflict):  # never back
            self.as_(self.cook, "order.move", {"id": o["id"], "to": "preparing"})
        self.as_(self.waiter, "order.pay", {"id": o["id"], "method": "mobile_money"})
        self.as_(self.cook, "order.move", {"id": o["id"], "to": "served"})
        with self.assertRaises(Conflict):
            self.as_(self.waiter, "order.pay", {"id": o["id"]})

        other = self.as_(self.waiter, "order.take", {"lines": [{"recipe": self.chai["id"]}], "channel": "takeaway"})
        self.as_(self.cook, "order.move", {"id": other["id"], "to": "cancelled", "reason": "Left"})
        day = self.as_(self.boss, "summary", {})
        self.assertEqual((day["orders"], day["served"], day["cancelled"], day["takings"], day["cost"], day["margin"]),
                         (1, 1, 1, "13000.00", "5500.00", "7500.00"))  # 2 x 2,600 + 300
        self.assertEqual(day["by_method"], {"mobile_money": "13000.00"})
        self.assertEqual(day["top_dishes"][0], {"name": "Pilau", "quantity": "2.000"})

    def test_checks(self):
        with self.assertRaises(Invalid):
            self.as_(self.waiter, "order.take", {"lines": []})
        with self.assertRaises(Invalid):
            self.as_(self.waiter, "order.take", {"lines": [{"recipe": self.chai["id"]}], "channel": "drone"})
        self.call("recipes.recipe.set", {"id": self.chai["id"], "active": False}, self.boss, self.cafe)
        with self.assertRaises(Invalid):
            self.as_(self.waiter, "order.take", {"lines": [{"recipe": self.chai["id"]}]})
        paid = self.as_(self.waiter, "order.take", {"lines": [{"recipe": self.pilau["id"]}]})
        self.as_(self.waiter, "order.pay", {"id": paid["id"]})
        with self.assertRaises(Conflict):
            self.as_(self.cook, "order.move", {"id": paid["id"], "to": "cancelled"})
        boss, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("kitchen.order.move", {"id": paid["id"], "to": "ready"}, boss, other)
