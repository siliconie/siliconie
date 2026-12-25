import json

from django.core.serializers.json import DjangoJSONEncoder

from siliconie.kernel import Credentials, Invalid, NotFound, Request, execute
from siliconie.kernel.testing import AttackTests, LayerTests

from support import RecipesTestCase


class Layers(LayerTests):
    package = "siliconie.recipes"


class Attacks(AttackTests):
    packages = ["recipes"]


class Costing(RecipesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.cafe = self.owner("Mama")
        self.pilau = self.manage("recipe.set", {
            "name": "Pilau", "category": "Mains", "portions": 10, "price": "6000", "allergens": ["none"],
            "lines": [{"name": "Rice", "quantity": "2", "unit": "kg", "unit_cost": "3200"},
                      {"name": "Beef", "quantity": "1.5", "unit": "kg", "unit_cost": "12000"},
                      {"name": "Spices", "quantity": "1", "unit": "pack", "unit_cost": "1600"}]})

    def manage(self, op, data):
        return self.call(f"recipes.{op}", data, self.boss, self.cafe)

    def menu(self):
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation="recipes.public.menu", input={"place": str(self.cafe["id"])},
                                  container=self.root.id, audience="member",
                                  credentials=Credentials({}, "198.51.100.7")))
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def test_costing_margins_and_the_price_for_a_margin(self):
        p = self.pilau
        self.assertEqual((p["cost"], p["portion_cost"], p["margin"], p["margin_percent"]),
                         ("26000.00", "2600.00", "3400.00", "56.7"))
        self.assertEqual([x["cost"] for x in p["lines"]], ["6400.00", "18000.00", "1600.00"])
        self.assertEqual(self.manage("price_for", {"id": p["id"], "margin": "70"})["price"], "8700.00")
        with self.assertRaises(Invalid):
            self.manage("price_for", {"id": p["id"], "margin": "100"})
        with self.assertRaises(Invalid):
            self.manage("recipe.set", {"name": "Free soup", "on_menu": True})

    def test_the_menu_shows_prices_never_costs(self):
        self.assertEqual(self.menu()["categories"], [])
        self.manage("recipe.set", {"id": self.pilau["id"], "on_menu": True})
        self.manage("recipe.set", {"name": "Chai", "category": "Drinks", "price": "1000", "on_menu": True})
        menu = self.menu()["categories"]
        self.assertEqual([(c["name"], [i["name"] for i in c["items"]]) for c in menu],
                         [("Drinks", ["Chai"]), ("Mains", ["Pilau"])])
        self.assertNotIn("portion_cost", menu[1]["items"][0])
        boss, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("recipes.recipe.show", {"id": self.pilau["id"]}, boss, other)
