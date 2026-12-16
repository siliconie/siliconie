from unittest import mock
from uuid import uuid4

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.assets.interface import api as assets
from siliconie.roster.interface import api as roster
from siliconie.routing.interface import api as routing
from siliconie.routing.interface.manage import PLAN, READ
from siliconie.routing.interface.member import GO

SHIPMENT = "logistics.shipment"
SHOP = {"region": "Dar es Salaam", "district": "Ilala", "street": "Uhuru St", "lat": -6.8160, "lng": 39.2800}
FAR = {"region": "Dar es Salaam", "district": "Kinondoni", "street": "Bagamoyo Rd", "lat": -6.7200, "lng": 39.2300}
NEAR = {"region": "Dar es Salaam", "district": "Ilala", "street": "Kariakoo", "lat": -6.8200, "lng": 39.2700}
NOWHERE = {"street": "Somewhere"}  # no region or district: not even a rough point


class Layers(LayerTests):
    package = "siliconie.routing"


class Attacks(AttackTests):
    packages = ["routing"]


class Routing(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in (PLAN, READ):
            self.grants.grant(self.boss, p, self.place)
        self.rider_token, self.rider = self.auth.issue()
        self.grants.grant(self.rider, GO, self.place)
        with mock.patch("siliconie.container.interface.api.is_member", return_value=True):
            self.crew = roster.add(self.place.id, self.rider.id, {"name": "Baraka", "skills": ["driver"]})
        self.van = assets.add(self.place.id, assets.VEHICLE, {"name": "Van"})

    def op(self, operation, data=None, place=None, token=None):
        return self.call(operation, data, token=token or self.token, container=place or self.place).data

    def round(self, **extra):
        return self.op("routing.trip.plan", {"crew": str(self.crew["id"]), "asset": str(self.van["id"]), "stops": [
            {"kind": "dropoff", "address": FAR, "subject_type": SHIPMENT, "subject_ids": ["a"]},
            {"kind": "pickup", "address": SHOP, "subject_type": SHIPMENT, "subject_ids": ["a", "b", "c"]},
            {"kind": "dropoff", "address": NOWHERE, "subject_type": SHIPMENT, "subject_ids": ["c"]},
            {"kind": "dropoff", "address": NEAR, "subject_type": SHIPMENT, "subject_ids": ["b"]}], **extra})

    def test_a_trip_is_planned_with_pickups_first_then_the_nearest_stop(self):
        kept = self.round()
        self.assertEqual([s["subject_ids"] for s in kept["stops"]], [["a"], ["a", "b", "c"], ["c"], ["b"]])
        best = self.round(optimise=True)
        self.assertEqual([s["subject_ids"] for s in best["stops"]], [["a", "b", "c"], ["b"], ["a"], ["c"]])
        self.assertLess(best["distance_km"], kept["distance_km"])
        self.assertEqual(best["status"], "planned")

    def test_stops_typed_without_a_point_are_placed_roughly_by_their_district_or_region(self):
        trip = self.op("routing.trip.plan", {"crew": str(self.crew["id"]), "optimise": True, "stops": [
            {"kind": "pickup", "address": {"region": "Dar es Salaam", "district": "Ilala", "street": "Uhuru St"}},
            {"kind": "dropoff", "address": {"region": "Arusha", "street": "Sokoine Rd"}},
            {"kind": "dropoff", "address": {"region": "Pwani", "street": "Kibaha stand"}},
            {"kind": "dropoff", "address": {"region": "Atlantis"}}]})
        regions = [s["address"]["region"] for s in trip["stops"]]
        self.assertEqual(regions, ["Dar es Salaam", "Pwani", "Arusha", "Atlantis"])
        self.assertGreater(trip["distance_km"], 400)
        self.assertEqual([s["point"] and s["point"]["exact"] for s in trip["stops"]], [False, False, False, None])
        exact = self.round()["stops"][0]["point"]
        self.assertEqual((exact["lat"], exact["lng"], exact["exact"]), (FAR["lat"], FAR["lng"], True))

    def test_stops_move_on_and_the_trip_finishes(self):
        trip = self.round(optimise=True)
        pickup, b, a, c = trip["stops"]
        moved = self.op("routing.stop.record", {"trip": str(trip["id"]), "stop": str(pickup["id"]),
                                                "status": "done"}, token=self.rider_token)
        self.assertEqual((moved["status"], moved["done"]), ("started", 1))
        with self.assertRaises(Invalid):  # skipping says why
            self.op("routing.stop.update", {"trip": str(trip["id"]), "stop": str(c["id"]), "status": "skipped"})
        self.op("routing.stop.update", {"trip": str(trip["id"]), "stop": str(c["id"]), "status": "skipped",
                                        "reason": "Closed"})
        with system_context(self.place.id) as ctx:
            self.assertEqual(routing.settle(ctx, self.place.id, SHIPMENT, "b", routing.DROPOFF, routing.DONE), 1)
            self.assertEqual(routing.settle(ctx, self.place.id, SHIPMENT, "b", routing.DROPOFF, routing.DONE), 0)
            routing.settle(ctx, self.place.id, SHIPMENT, "a", routing.DROPOFF, routing.DONE)
        done = self.op("routing.trip.show", {"id": str(trip["id"])})
        self.assertEqual(done["status"], "finished")
        self.assertEqual(self.op("routing.trip.mine", token=self.rider_token), [])
        with self.assertRaises(Conflict):
            self.op("routing.trip.cancel", {"id": str(trip["id"])})

    def test_the_person_going_sees_and_moves_only_their_own_trips(self):
        trip = self.round()
        mine = self.op("routing.trip.mine", token=self.rider_token)
        self.assertEqual([t["id"] for t in mine], [str(trip["id"])])
        other_token, other = self.auth.issue()
        self.grants.grant(other, GO, self.place)
        with self.assertRaises(NotFound):
            self.op("routing.stop.record", {"trip": str(trip["id"]), "stop": str(trip["stops"][0]["id"]),
                                            "status": "arrived"}, token=other_token)

    def test_only_a_planned_trip_changes_and_crew_and_assets_are_the_places(self):
        trip = self.round()
        changed = self.op("routing.trip.update", {"id": str(trip["id"]), "name": "Morning",
                                                  "stops": [{"kind": "visit", "address": NEAR}]})
        self.assertEqual((changed["name"], len(changed["stops"]), changed["distance_km"]), ("Morning", 1, None))
        self.op("routing.trip.start", {"id": str(trip["id"])})
        with self.assertRaises(Conflict):
            self.op("routing.trip.update", {"id": str(trip["id"]), "name": "Late"})
        with self.assertRaises(Conflict):
            self.op("routing.trip.plan", {"crew": str(uuid4()), "stops": [{"kind": "visit", "address": NEAR}]})
        elsewhere_van = assets.add(self.directory.add().id, assets.VEHICLE, {"name": "Theirs"})
        with self.assertRaises(Conflict):
            self.op("routing.trip.plan", {"asset": str(elsewhere_van["id"]),
                                          "stops": [{"kind": "visit", "address": NEAR}]})
        for stops in ([], [{"kind": "fly", "address": NEAR}], [{"kind": "visit", "address": {}}]):
            with self.assertRaises(Invalid):
                self.op("routing.trip.plan", {"stops": stops})

    def test_another_places_trips_cannot_be_reached(self):
        trip = self.round()
        elsewhere = self.directory.add()
        for p in (PLAN, READ):
            self.grants.grant(self.boss, p, elsewhere)
        self.assertEqual(self.op("routing.trip.list", place=elsewhere)["items"], [])
        for op, data in (("routing.trip.show", {"id": str(trip["id"])}),
                         ("routing.trip.cancel", {"id": str(trip["id"])})):
            with self.assertRaises(NotFound):
                self.op(op, data, place=elsewhere)
