import json

from django.core.serializers.json import DjangoJSONEncoder

from siliconie.kernel import Conflict, Credentials, Forbidden, Invalid, NotFound, Request, execute
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.lots.infrastructure.models import LotEvent

from support import LotsTestCase


class Layers(LayerTests):
    package = "siliconie.lots"


class Attacks(AttackTests):
    packages = ["lots"]


class Keeping(LotsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.coop = self.owner("Kahawa")
        self.keeper = self.person("Juma")
        self.join(self.keeper, self.coop)
        self.grant(self.keeper, "lot_keeper", self.coop)

    def do(self, op, data, by=None):
        return self.call(f"lots.lot.{op}", data, by or self.boss, self.coop)

    def trace(self, code):
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation="lots.public.trace", input={"code": code}, container=self.root.id,
                                  audience="member", credentials=Credentials({}, "198.51.100.7")))
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def test_from_the_farm_to_a_bag_and_back(self):
        a = self.do("create", {"product": "Coffee cherry", "quantity": "1200", "origin": "Mama Neema's farm",
                               "region": "Kilimanjaro", "public": True}, self.keeper)
        b = self.do("create", {"product": "Coffee cherry", "quantity": "800", "origin": "Baba Juma's farm",
                               "region": "Kilimanjaro", "public": True}, self.keeper)
        self.do("record", {"lot": a["id"], "kind": "tested", "data": {"moisture": "11%"}}, self.keeper)
        green = self.do("combine", {"inputs": [{"lot": a["id"]}, {"lot": b["id"], "quantity": "500"}],
                                    "how": "process", "product": "Green coffee AA", "quantity": "340"}, self.keeper)
        self.assertEqual(self.do("show", {"id": a["id"]})["status"], "used")
        self.assertEqual(self.do("show", {"id": b["id"]})["quantity"], "300.000")
        bags = self.do("split", {"id": green["id"], "parts": [{"quantity": "60"}, {"quantity": "60"}]}, self.keeper)
        self.assertEqual(len(bags["items"]), 2)
        bag = bags["items"][0]
        self.do("record", {"lot": bag["id"], "kind": "sold", "quantity": "60", "data": {"to": "Hamburg"}},
                self.keeper)
        self.assertEqual(self.do("show", {"id": bag["id"]})["status"], "used")

        seen = self.trace(bag["code"].lower())
        self.assertEqual(seen["product"], "Green coffee AA")
        self.assertTrue(seen["sound"])
        self.assertEqual(sorted(x["origin"] for x in seen["from"] if x["origin"]),
                         ["Baba Juma's farm", "Mama Neema's farm"])
        self.assertNotIn("sold", [x["kind"] for x in seen["history"]])  # who bought isn't public

        with self.assertRaises(Conflict):  # used up
            self.do("record", {"lot": a["id"], "kind": "moved"}, self.keeper)
        self.assertTrue(self.do("check", {"id": green["id"]})["sound"])
        first = LotEvent.objects.filter(lot_id=green["id"], seq=1).first()
        first.note = "changed quietly"
        first.save()
        self.assertEqual(self.do("check", {"id": green["id"]})["problems"], ["entry 1: changed after it was recorded"])

    def test_recall_reaches_what_was_made_from_it(self):
        a = self.do("create", {"product": "Milk", "quantity": "500", "unit": "l"})
        b = self.do("create", {"product": "Milk", "quantity": "300", "unit": "l"})
        tank = self.do("combine", {"inputs": [{"lot": a["id"]}, {"lot": b["id"]}]})
        self.assertEqual(tank["quantity"], "800.000")
        cheese = self.do("combine", {"inputs": [{"lot": tank["id"], "quantity": "400"}], "how": "process",
                                     "product": "Cheese", "quantity": "40", "unit": "kg"})
        with self.assertRaises(Forbidden):  # keepers don't recall
            self.do("recall", {"id": b["id"], "reason": "Antibiotics found"}, self.keeper)
        hit = self.do("recall", {"id": b["id"], "reason": "Antibiotics found"})
        self.assertEqual(sorted(x["product"] for x in hit["items"]), ["Cheese", "Milk", "Milk"])
        self.assertEqual(self.do("show", {"id": a["id"]})["status"], "used")  # a went in, but isn't from b
        self.assertEqual(self.do("show", {"id": cheese["id"]})["status"], "recalled")

    def test_checks(self):
        a = self.do("create", {"product": "Ore", "quantity": "10", "unit": "t"})
        with self.assertRaises(Invalid):
            self.do("split", {"id": a["id"], "parts": [{"quantity": "8"}, {"quantity": "3"}]})
        with self.assertRaises(Invalid):
            self.do("record", {"lot": a["id"], "kind": "teleported"})
        with self.assertRaises(Invalid):
            self.do("create", {"product": "Ore", "quantity": "0"})
        with self.assertRaises(NotFound):  # private lots can't be traced
            self.trace(a["code"])
        boss, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("lots.lot.show", {"id": a["id"]}, boss, other)
