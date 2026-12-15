from siliconie.kernel import Invalid, NotFound, TypeSpec, types
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.assets.interface import api as assets
from siliconie.assets.interface.manage import KEEP, READ


class Layers(LayerTests):
    package = "siliconie.assets"


class Attacks(AttackTests):
    packages = ["assets"]


class Assets(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, self.place)

    def op(self, operation, data=None, place=None):
        return self.call(operation, data, token=self.token, container=place or self.place).data

    def test_a_place_keeps_its_vehicles_and_boats(self):
        van = self.op("assets.asset.create", {"kind": "assets.vehicle", "identifier": "T 123 ABC",
                                              "capacity_kg": "800.5", "seats": 3})
        self.assertEqual((van["name"], van["mode"], van["capacity_kg"], van["status"]),
                         ("T 123 ABC", "road", "800.5", "available"))
        boat = self.op("assets.asset.create", {"kind": "assets.vessel", "name": "Mv Kigoma", "mode": "inland_water"})
        self.op("assets.asset.update", {"id": str(van["id"]), "status": "maintenance"})
        listed = self.op("assets.asset.list")
        self.assertEqual([(a["name"], a["status"]) for a in listed["items"]],
                         [("T 123 ABC", "maintenance"), ("Mv Kigoma", "available")])
        self.assertEqual(listed["kinds"], ["assets.aircraft", "assets.machine", "assets.vehicle", "assets.vessel"])
        self.op("assets.asset.update", {"id": str(boat["id"]), "status": "retired"})
        self.assertEqual([a["name"] for a in self.op("assets.asset.list")["items"]], ["T 123 ABC"])
        self.assertEqual(len(self.op("assets.asset.list", {"retired": True})["items"]), 2)
        self.assertFalse(assets.asset(boat["id"])["active"])

    def test_wrong_values_are_refused(self):
        for data in ({"kind": "assets.vehicle"}, {"kind": "assets.vessel", "name": "x", "mode": "road"},
                     {"kind": "assets.vehicle", "name": "x", "capacity_kg": "-1"},
                     {"kind": "assets.vehicle", "name": "x", "seats": True}):
            with self.assertRaises(Invalid):
                self.op("assets.asset.create", data)
        for kind in ("assets.asset", "ship"):  # the base is abstract; ship is not a kind
            with self.assertRaises(NotFound):
                self.op("assets.asset.create", {"kind": kind, "name": "x"})
        van = self.op("assets.asset.create", {"kind": "assets.vehicle", "name": "Van"})
        with self.assertRaises(Invalid):
            self.op("assets.asset.update", {"id": str(van["id"]), "status": "lost"})

    def test_another_places_assets_cannot_be_reached(self):
        van = self.op("assets.asset.create", {"kind": "assets.vehicle", "name": "Van"})
        elsewhere = self.directory.add()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, elsewhere)
        self.assertEqual(self.op("assets.asset.list", place=elsewhere)["items"], [])
        for op, data in (("assets.asset.show", {"id": str(van["id"])}),
                         ("assets.asset.update", {"id": str(van["id"]), "name": "Mine"})):
            with self.assertRaises(NotFound):
                self.op(op, data, place=elsewhere)

    def test_packages_add_kinds_and_keep_assets_through_the_api(self):
        with types.use("test", TypeSpec("crane", extends="assets.asset", parent_version=1)):
            crane = assets.add(self.place.id, "crane", {"name": "Crane 1", "mode": "rails", "capacity_kg": 20000})
            self.assertEqual((crane["kind"], crane["mode"]), ("crane", "rails"))
        changed = assets.change(crane["id"], {"kind": "assets.machine"})
        self.assertEqual((changed["kind"], changed["mode"]), ("assets.machine", ""))
        self.assertEqual([a["name"] for a in assets.of_place(self.place.id, [assets.MACHINE])], ["Crane 1"])
        self.assertIsNone(assets.asset("not-an-id"))
