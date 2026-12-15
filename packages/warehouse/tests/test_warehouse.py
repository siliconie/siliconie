from decimal import Decimal

from siliconie.kernel import Conflict, Invalid, NotFound, deliver
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.settlement.interface import api as settlement


class Layers(LayerTests):
    package = "siliconie.warehouse"


class Attacks(AttackTests):
    packages = ["warehouse"]


class Warehouse(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.store_, self.client, self.agent = self.directory.add(), self.directory.add(), self.directory.add()
        self.tokens = {}
        for place, perms in ((self.store_, ("warehouse.operate",)), (self.client, ("warehouse.store",)),
                             (self.agent, ("customs.clear",))):
            token, person = self.auth.issue()
            for p in perms:
                self.grants.grant(person, p, place)
            self.tokens[place.id] = token
        self.rack = self.op(self.store_, "warehouse.location.create", {"code": "a-01", "kind": "rack"})
        self.bond = self.op(self.store_, "warehouse.location.create", {"code": "B-01", "kind": "bonded"})

    def op(self, place, operation, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            out = self.call(operation, data, token=self.tokens[place.id], container=place).data
        with self.captureOnCommitCallbacks(execute=True):
            deliver()
        return out

    def receive(self, **extra):
        return self.op(self.store_, "warehouse.lot.receive", {
            "client": str(self.client.id), "sku": "cof-60", "description": "Coffee, 60 kg bags", "quantity": "100",
            "unit": "bag", "location": str(self.rack["id"]), **extra})

    def test_goods_are_received_moved_counted_released_and_charged(self):
        self.assertEqual(self.rack["code"], "A-01")
        lot = self.receive(charge="20000")
        self.assertEqual((lot["sku"], lot["quantity"], lot["held"]), ("COF-60", "100", False))
        floor = self.op(self.store_, "warehouse.location.create", {"code": "F-01", "kind": "floor"})
        part = self.op(self.store_, "warehouse.lot.move", {"id": str(lot["id"]), "location": str(floor["id"]),
                                                           "quantity": "30"})
        self.assertEqual((part["quantity"], part["location"]), ("30", floor["id"]))
        counted = self.op(self.store_, "warehouse.lot.count", {"id": str(lot["id"]), "counted": "68",
                                                               "note": "Two bags torn"})
        self.assertEqual(counted["quantity"], "68")
        mine = self.op(self.client, "warehouse.stock.mine")
        self.assertEqual(sorted(x["quantity"] for x in mine), ["30", "68"])

        asked = self.op(self.client, "warehouse.release.request", {
            "warehouse": str(self.store_.id), "lines": [{"lot": str(lot["id"]), "quantity": "50"}],
            "deliver_to": {"region": "Dar es Salaam", "label": "Kariakoo shop"}, "reference": "PO-7"})
        with self.assertRaises(Conflict) as caught:  # 50 of 68 reserved: 20 more is too many
            self.op(self.client, "warehouse.release.request", {
                "warehouse": str(self.store_.id), "lines": [{"lot": str(lot["id"]), "quantity": "20"}]})
        self.assertEqual(caught.exception.code, "not_enough_stock")
        with self.assertRaises(Conflict):  # a count below what is reserved
            self.op(self.store_, "warehouse.lot.count", {"id": str(lot["id"]), "counted": "40"})
        sent = self.op(self.store_, "warehouse.release.dispatch", {"id": str(asked["id"]), "charge": "15000"})
        self.assertEqual(sent["status"], "dispatched")
        shown = self.op(self.store_, "warehouse.lot.show", {"id": str(lot["id"])})
        self.assertEqual((shown["quantity"], shown["reserved"]), ("18", "0"))
        self.assertEqual([m["kind"] for m in shown["movements"]], ["received", "moved", "counted", "released"])
        owed = settlement.balances(self.client.id)
        self.assertEqual([(str(x["place"]), x["owed"]) for x in owed], [(str(self.store_.id), Decimal("35000.00"))])
        with self.assertRaises(Conflict):
            self.op(self.client, "warehouse.release.cancel", {"id": str(asked["id"])})

    def test_goods_awaiting_customs_stay_in_bond_until_cleared(self):
        declared = self.op(self.agent, "customs.declaration.create", {
            "direction": "import", "client": str(self.client.id),
            "lines": [{"hs_code": "090111", "description": "Coffee", "origin": "ET", "value": "1000"}]})
        with self.assertRaises(Invalid) as caught:
            self.receive(declaration=str(declared["id"]))
        self.assertEqual(caught.exception.fields, {"location": "bonded_location_required"})
        lot = self.receive(declaration=str(declared["id"]), location=str(self.bond["id"]))
        self.assertTrue(lot["held"])
        with self.assertRaises(Invalid):  # not out of the bonded area while held
            self.op(self.store_, "warehouse.lot.move", {"id": str(lot["id"]), "location": str(self.rack["id"])})
        ask = {"warehouse": str(self.store_.id), "lines": [{"lot": str(lot["id"]), "quantity": "1"}]}
        with self.assertRaises(Conflict) as caught:
            self.op(self.client, "warehouse.release.request", ask)
        self.assertEqual(caught.exception.code, "lot_in_bond")

        self.op(self.agent, "customs.tariff.set", {"hs_prefix": "09", "duty": "25", "vat": "18"})
        self.op(self.agent, "customs.declaration.submit", {"id": str(declared["id"])})
        self.op(self.agent, "customs.declaration.assess", {"id": str(declared["id"]), "entry_number": "E-1"})
        self.op(self.agent, "customs.declaration.clear", {"id": str(declared["id"])})
        self.assertFalse(self.op(self.client, "warehouse.stock.mine")[0]["held"])
        self.op(self.store_, "warehouse.lot.move", {"id": str(lot["id"]), "location": str(self.rack["id"])})
        asked = self.op(self.client, "warehouse.release.request", ask)
        self.op(self.client, "warehouse.release.cancel", {"id": str(asked["id"])})
        self.assertEqual(self.op(self.client, "warehouse.stock.mine")[0]["free"], "100")

    def test_a_declaration_for_someone_else_is_refused(self):
        other = self.directory.add()
        declared = self.op(self.agent, "customs.declaration.create", {
            "direction": "import", "client": str(other.id),
            "lines": [{"hs_code": "090111", "description": "Coffee", "origin": "ET", "value": "1000"}]})
        with self.assertRaises(Invalid) as caught:
            self.receive(declaration=str(declared["id"]), location=str(self.bond["id"]))
        self.assertEqual(caught.exception.fields, {"declaration": "declaration_not_for_client"})

    def test_places_reach_only_their_own_goods_and_locations(self):
        lot = self.receive()
        with self.assertRaises(Conflict):
            self.op(self.store_, "warehouse.location.create", {"code": "A-01"})
        with self.assertRaises(Invalid):
            self.op(self.store_, "warehouse.location.create", {"code": "Z-9", "kind": "shelf"})
        stranger = self.directory.add()
        token, person = self.auth.issue()
        self.grants.grant(person, "warehouse.store", stranger)
        self.tokens[stranger.id] = token
        with self.assertRaises(NotFound):
            self.op(stranger, "warehouse.release.request", {
                "warehouse": str(self.store_.id), "lines": [{"lot": str(lot["id"]), "quantity": "1"}]})
        self.assertEqual(self.op(stranger, "warehouse.stock.mine"), [])
