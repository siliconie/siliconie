from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from siliconie.kernel import ANONYMOUS, Conflict, Forbidden, Invalid, NotFound, deliver
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.schedules.interface import api as schedules
from siliconie.settlement.interface import api as settlement

DAR = {"region": "Dar es Salaam", "district": "Ilala", "label": "Dar port", "street": "Sokoine Drive"}
MOMBASA = {"country": "KE", "region": "Mombasa", "label": "Kilindini"}
TOMORROW = datetime.now(ZoneInfo("Africa/Dar_es_Salaam")).date() + timedelta(days=1)


class Layers(LayerTests):
    package = "siliconie.freight"


class Attacks(AttackTests):
    packages = ["freight"]


class Freight(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.line, self.shop = self.directory.add(), self.directory.add()
        self.line_token, line_boss = self.auth.issue()
        self.shop_token, shop_boss = self.auth.issue()
        self.grants.grant(ANONYMOUS, "freight.public", self.line)
        for p in ("freight.book", "freight.operate", "schedules.manage", "schedules.read", "claims.read",
                  "claims.decide"):
            self.grants.grant(line_boss, p, self.line)
        for p in ("freight.book", "freight.operate", "claims.file"):
            self.grants.grant(shop_boss, p, self.shop)
        self.as_line("schedules.timetable.create", {
            "service": "freight.sea", "name": "Dar - Mombasa", "origin": DAR, "destination": MOMBASA,
            "weekdays": list(range(7)), "times": ["10:00"], "minutes": 60 * 30,
            "capacity": {"kg": 20000, "m3": 60}, "public": True})
        day = TOMORROW.isoformat()
        self.departure = self.as_line("schedules.departure.list", {"start": day, "end": day})[0]

    def as_line(self, operation, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            out = self.call(operation, data, token=self.line_token, container=self.line).data
        with self.captureOnCommitCallbacks(execute=True):
            deliver()
        return out

    def as_shop(self, operation, data=None):
        return self.call(operation, data, token=self.shop_token, container=self.shop).data

    def book(self, **extra):
        return self.as_shop("freight.booking.request", {
            "departure": str(self.departure["id"]), "description": "Coffee in bags", "kg": "5000", "m3": "12",
            "pieces": 200, "value": "40000000", "currency": "TZS", "consignee_name": "Juma",
            "consignee_phone": "+254700000000", **extra})

    def room(self):
        return schedules.departure(self.departure["id"])["room"]

    def test_a_booking_is_held_confirmed_loaded_charged_tracked_and_claimed(self):
        b = self.book()
        self.assertEqual((b["status"], b["mode"], b["bill_number"]), ("requested", "sea", None))
        self.assertEqual(self.room(), {"kg": "15000", "m3": "48"})
        self.assertEqual([x["id"] for x in self.as_line("freight.booking.received")["items"]], [b["id"]])
        with self.assertRaises(Conflict):  # not before it is confirmed
            self.as_line("freight.booking.record", {"id": str(b["id"]), "status": "loaded"})
        confirmed = self.as_line("freight.booking.confirm", {"id": str(b["id"]), "charge": "1500000"})
        self.assertTrue(confirmed["bill_number"].startswith("BL"))
        self.as_line("freight.booking.record", {"id": str(b["id"]), "status": "loaded"})
        owed = settlement.balances(self.shop.id)
        self.assertEqual([(str(x["place"]), x["owed"]) for x in owed], [(str(self.line.id), Decimal("1500000.00"))])
        with self.assertRaises(Conflict):  # loaded: too late to call off
            self.as_shop("freight.booking.cancel", {"id": str(b["id"])})
        self.as_line("freight.booking.record", {"id": str(b["id"]), "status": "departed"})

        seen = self.call("freight.track", {"bill_number": confirmed["bill_number"].lower()},
                         container=self.line).data
        self.assertEqual([s["status"] for s in seen["steps"]], ["requested", "confirmed", "loaded", "departed"])
        self.assertNotIn("Juma", str(seen))
        self.assertNotIn("Sokoine", str(seen))

        claim = {"subject_type": "freight.booking", "subject_id": str(b["id"]), "kind": "damaged",
                 "description": "Wet bags", "amount": "2000000"}
        filed = self.as_shop("claims.claim.file", claim)
        self.assertEqual(filed["subject_label"], confirmed["bill_number"])
        self.as_line("claims.claim.decide", {"id": str(filed["id"]), "approve": True, "amount": "500000"})
        self.assertEqual(settlement.balances(self.shop.id)[0]["owed"], Decimal("1000000.00"))

    def test_rejected_or_cancelled_bookings_give_their_space_back(self):
        a, b = self.book(), self.book(kg="2000", m3="0")
        self.as_line("freight.booking.reject", {"id": str(a["id"]), "reason": "No reefer space"})
        self.as_shop("freight.booking.cancel", {"id": str(b["id"]), "reason": "Order changed"})
        self.assertEqual(self.room(), {"kg": "20000", "m3": "60"})
        with self.assertRaises(Conflict):
            self.as_line("freight.booking.confirm", {"id": str(a["id"]), "charge": "1"})
        with self.assertRaises(Invalid):
            self.as_line("freight.booking.reject", {"id": str(self.book()["id"]), "reason": " "})

    def test_too_much_cargo_or_wrong_departures_are_refused(self):
        with self.assertRaises(Conflict) as caught:
            self.book(kg="30000")
        self.assertEqual(caught.exception.code, "departure_full")
        with self.assertRaises(Invalid):
            self.book(kg="0", m3="0", pieces=0)
        leaves = datetime.now(ZoneInfo("UTC")) + timedelta(days=2)
        ferry = self.as_line("schedules.departure.create", {
            "service": "ferry.passenger", "origin": DAR, "destination": MOMBASA, "departs_at": leaves.isoformat(),
            "arrives_at": (leaves + timedelta(hours=3)).isoformat(), "public": True})
        with self.assertRaises(Invalid):
            self.book(departure=str(ferry["id"]))
        private = self.as_line("schedules.departure.create", {
            "service": "freight.air", "origin": DAR, "destination": MOMBASA, "departs_at": leaves.isoformat(),
            "arrives_at": (leaves + timedelta(hours=1)).isoformat()})
        with self.assertRaises(NotFound):
            self.book(departure=str(private["id"]))

    def test_each_side_sees_only_its_own_bookings(self):
        b = self.book()
        with self.assertRaises(NotFound):
            self.as_line("freight.booking.show", {"id": str(b["id"])})
        with self.assertRaises(NotFound):
            self.as_shop("freight.booking.confirm", {"id": str(b["id"]), "charge": "1"})
        self.assertEqual(self.as_line("freight.booking.received")["items"][0]["id"], b["id"])
        self.assertEqual(self.as_shop("freight.booking.list", {"status": "requested"})["items"][0]["id"], b["id"])
        with self.assertRaises(Forbidden):  # nobody claims before the carrier took it
            self.as_shop("claims.claim.file", {"subject_type": "freight.booking", "subject_id": str(b["id"]),
                                               "kind": "lost", "amount": "1", "description": "x"})
