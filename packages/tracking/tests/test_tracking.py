from contextlib import ExitStack
from datetime import timedelta
from unittest import mock

from siliconie.kernel import Conflict, Invalid, NotFound, TypeSpec, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import OutboxEvent
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.tracking.application import following, personal
from siliconie.tracking.interface import api as tracking
from siliconie.tracking.interface.api import Subject
from siliconie.tracking.interface.member import FOLLOW, REPORT
from siliconie.tracking.models import Position

PARCEL = "parcel"


class Parcels(Subject):
    """Parcels in memory: who may follow each, who carries it, and whether it is moving."""

    type = PARCEL

    def __init__(self):
        self.parcels = {}

    def add(self, pid, place, followers=(), carrier=None, live=True):
        self.parcels[pid] = {"place": place, "followers": set(followers), "carrier": carrier, "live": live}

    def place(self, subject_id):
        found = self.parcels.get(subject_id)
        return found["place"] if found else None

    def can_follow(self, ctx, subject_id):
        found = self.parcels[subject_id]
        return ctx.actor.id in found["followers"] or ctx.actor.id == found["carrier"]

    def can_report(self, ctx, subject_id):
        return ctx.actor.id == self.parcels[subject_id]["carrier"]

    def live(self, subject_id):
        return self.parcels[subject_id]["live"]


class Layers(LayerTests):
    package = "siliconie.tracking"


class Attacks(AttackTests):
    packages = ["tracking"]


class Tracking(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.parcels = Parcels()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec(PARCEL), implements={PARCEL: ["tracking.subject"]}))
        stack.enter_context(registry.use("tracking.subject", self.parcels))
        self.addCleanup(stack.close)
        self.place = self.directory.add()
        self.driver_token, self.driver = self.auth.issue()
        self.buyer_token, self.buyer = self.auth.issue()
        self.stranger_token, self.stranger = self.auth.issue()
        for who in (self.driver, self.buyer, self.stranger):
            self.grants.grant(who, FOLLOW, self.place)
            self.grants.grant(who, REPORT, self.place)
        self.parcels.add("p-1", self.place.id, followers=[self.buyer.id], carrier=self.driver.id)

    def op(self, operation, token, **data):
        return self.call(operation, {"subject_type": PARCEL, "subject_id": "p-1", **data}, token=token,
                         container=self.place).data

    def record(self, code, subject="p-1", **kw):
        with system_context() as ctx:
            return tracking.record(ctx, PARCEL, subject, code, **kw)

    def test_milestones_are_kept_in_order_and_told(self):
        self.record("picked_up", note="At the shop", lat=-6.8, lng=39.2)
        self.record("delivered")
        listed = self.op("tracking.milestone.list", self.buyer_token)
        self.assertEqual([(m["code"], m["note"]) for m in listed], [("picked_up", "At the shop"), ("delivered", "")])
        self.assertEqual((listed[0]["lat"], listed[0]["lng"]), (-6.8, 39.2))
        self.assertEqual(set(tracking.history(PARCEL, "p-1", full=False)[0]), {"code", "at"})  # nothing else shown
        self.assertEqual(OutboxEvent.objects.filter(name="tracking.milestone.recorded").count(), 2)

    def test_bad_milestones_and_unknown_things_are_refused(self):
        with self.assertRaises(Invalid):
            self.record("Picked Up")
        with self.assertRaises(Invalid):
            self.record("picked_up", lat=100, lng=0)
        with self.assertRaises(NotFound):
            self.record("picked_up", subject="p-404")
        with self.assertRaises(NotFound) as caught, system_context() as ctx:
            tracking.record(ctx, "nothing.trackable", "p-1", "picked_up")
        self.assertEqual(caught.exception.code, "tracking_subject_unknown")

    def test_the_carrier_reports_where_it_is_and_followers_see_it(self):
        shown = self.op("tracking.position.report", self.driver_token, lat=-6.80, lng=39.20, accuracy_m=12)
        self.assertEqual((shown["lat"], shown["lng"], shown["accuracy_m"]), (-6.80, 39.20, 12))
        again = self.op("tracking.position.report", self.driver_token, lat=-6.81, lng=39.21)
        self.assertEqual(again["lat"], -6.80)  # seconds later: not kept, the last one stands
        with mock.patch("siliconie.tracking.application.following.now",
                        return_value=Position.objects.get().at + timedelta(seconds=6)):
            self.op("tracking.position.report", self.driver_token, lat=-6.82, lng=39.22)
        seen = self.op("tracking.position.show", self.buyer_token)
        self.assertEqual(seen["latest"]["lat"], -6.82)
        self.assertEqual([p["lat"] for p in seen["trail"]], [-6.80, -6.82])
        self.assertEqual(tracking.position(PARCEL, "p-1")["lng"], 39.22)

    def test_only_those_the_package_allows_follow_or_report(self):
        for operation, data in (("tracking.position.report", {"lat": 1, "lng": 1}), ("tracking.position.show", {}),
                                ("tracking.milestone.list", {})):
            with self.assertRaises(NotFound):
                self.op(operation, self.stranger_token, **data)
        with self.assertRaises(NotFound):  # following is not carrying
            self.op("tracking.position.report", self.buyer_token, lat=1, lng=1)

    def test_positions_only_while_moving_and_checked(self):
        with self.assertRaises(Invalid):
            self.op("tracking.position.report", self.driver_token, lat=91, lng=1)
        with self.assertRaises(Invalid):
            self.op("tracking.position.report", self.driver_token, lat=1, lng=1, accuracy_m=-1)
        self.parcels.parcels["p-1"]["live"] = False
        with self.assertRaises(Conflict):
            self.op("tracking.position.report", self.driver_token, lat=1, lng=1)

    def test_old_positions_are_let_go_and_a_person_can_be_forgotten(self):
        self.op("tracking.position.report", self.driver_token, lat=1, lng=1)
        Position.objects.update(at=Position.objects.get().at - timedelta(days=31))
        self.op("tracking.position.report", self.driver_token, lat=2, lng=2)
        self.assertEqual(list(Position.objects.values_list("lat", flat=True)), [2])
        self.record("picked_up")
        self.assertEqual(len(personal.export(None, self.driver.id)["positions"]), 1)
        self.assertEqual(personal.erase(None, self.driver.id), 1)
        self.assertFalse(Position.objects.exists())
        self.assertEqual(len(following.history(PARCEL, "p-1")), 1)

