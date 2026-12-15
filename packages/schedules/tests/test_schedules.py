from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from siliconie.kernel import ANONYMOUS, Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.schedules.interface import api as schedules
from siliconie.schedules.interface.manage import KEEP, READ
from siliconie.schedules.interface.public import LOOK

DAR = {"region": "Dar es Salaam", "district": "Ilala", "label": "Dar port"}
ZANZIBAR = {"region": "Mjini Magharibi", "district": "Mjini", "label": "Malindi port"}
TODAY = datetime.now(ZoneInfo("Africa/Dar_es_Salaam")).date()


class Layers(LayerTests):
    package = "siliconie.schedules"


class Attacks(AttackTests):
    packages = ["schedules"]


class Schedules(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, self.place)

    def op(self, operation, data=None, place=None, token=None):
        return self.call(operation, data, token=token if token is not None else self.token,
                         container=place or self.place).data

    def ferry(self, **extra):
        return self.op("schedules.timetable.create", {
            "service": "freight.sea", "name": "Dar - Zanzibar", "origin": DAR, "destination": ZANZIBAR,
            "weekdays": [0, 1, 2, 3, 4, 5, 6], "times": ["07:00", "15:30"], "minutes": 120,
            "capacity": {"kg": 10000, "m3": 40}, "public": True, **extra})

    def days(self, n=6, **extra):
        start = TODAY + timedelta(days=1)
        return self.op("schedules.departure.list", {"start": start.isoformat(),
                                                    "end": (start + timedelta(days=n)).isoformat(), **extra})

    def test_a_timetable_makes_departures_in_its_time_zone_once(self):
        self.ferry()
        week = self.days()
        self.assertEqual(len(week), 14)
        first = datetime.fromisoformat(str(week[0]["departs_at"]))
        self.assertEqual(first.astimezone(ZoneInfo("Africa/Dar_es_Salaam")).strftime("%H:%M"), "07:00")
        self.assertEqual(first.astimezone(timezone.utc).strftime("%H:%M"), "04:00")
        self.assertEqual(datetime.fromisoformat(str(week[0]["arrives_at"])) - first, timedelta(minutes=120))
        self.assertEqual([d["id"] for d in self.days()], [d["id"] for d in week])  # asked again: the same runs
        self.assertEqual(week[0]["room"], {"kg": "10000", "m3": "40"})
        weekdays_only = self.ferry(name="Weekdays", weekdays=[0, 1, 2, 3, 4], times=["09:00"], public=False)
        self.assertEqual(len([d for d in self.days() if str(d["timetable"]) == str(weekdays_only["id"])]),
                         len([d for d in range(1, 8) if (TODAY + timedelta(days=d)).weekday() < 5]))

    def test_holds_take_capacity_and_a_full_or_closed_departure_refuses(self):
        self.ferry()
        d = self.days(0)[0]
        h = schedules.hold(d["id"], {"kg": 9000, "m3": 10}, "freight.booking", "b1")
        self.assertEqual(schedules.departure(d["id"])["room"], {"kg": "1000", "m3": "30"})
        with self.assertRaises(Conflict) as caught:
            schedules.hold(d["id"], {"kg": 1500}, "freight.booking", "b2")
        self.assertEqual(caught.exception.code, "departure_full")
        schedules.hold(d["id"], {"kg": 1000, "seats": 3}, "freight.booking", "b2")  # seats are not limited here
        self.assertTrue(schedules.release(h["id"]))
        self.assertFalse(schedules.release(h["id"]))
        self.assertEqual(schedules.departure(d["id"])["room"]["kg"], "9000")
        self.op("schedules.departure.update", {"id": str(d["id"]), "status": "cancelled", "note": "Storm"})
        with self.assertRaises(Conflict) as caught:
            schedules.hold(d["id"], {"kg": 1}, "freight.booking", "b3")
        self.assertEqual(caught.exception.code, "departure_closed")
        with self.assertRaises(Invalid):
            schedules.hold(self.days(0)[1]["id"], {"tons": 1}, "freight.booking", "b4")

    def test_anyone_finds_public_departures_between_regions_with_room(self):
        self.grants.grant(ANONYMOUS, LOOK, self.place)
        self.ferry()
        self.ferry(name="Private", public=False)
        start = (TODAY + timedelta(days=1)).isoformat()
        search = {"service": "freight.sea", "start": start, "end": start, "origin": {"region": "Dar es Salaam"},
                  "destination": {"region": "Mjini Magharibi"}}
        found = self.call("schedules.departure.search", search, container=self.place).data
        self.assertEqual(len(found), 2)
        self.assertNotIn("street", found[0]["origin"])
        full = {**search, "room": {"kg": 20000}}
        self.assertEqual(self.call("schedules.departure.search", full, container=self.place).data, [])
        back = {**search, "origin": {"region": "Mjini Magharibi"}, "destination": {"region": "Dar es Salaam"}}
        self.assertEqual(self.call("schedules.departure.search", back, container=self.place).data, [])
        with self.assertRaises(Invalid):
            far = (TODAY + timedelta(days=90)).isoformat()
            self.call("schedules.departure.search", {**search, "end": far}, container=self.place)

    def test_wrong_timetables_are_refused_and_one_off_departures_are_added(self):
        for wrong in ({"weekdays": [7]}, {"times": ["7am"]}, {"capacity": {"kg": -1}}, {"service": "Sea"},
                      {"time_zone": "Mars/Olympus"}, {"origin": {}}):
            with self.assertRaises(Invalid):
                self.ferry(**wrong)
        leaves = datetime.combine(TODAY + timedelta(days=3), datetime.min.time(), tzinfo=timezone.utc)
        one = self.op("schedules.departure.create", {"service": "freight.air", "origin": DAR,
                                                     "destination": ZANZIBAR, "departs_at": leaves.isoformat(),
                                                     "arrives_at": (leaves + timedelta(hours=1)).isoformat(),
                                                     "capacity": {"kg": 500}})
        self.assertIsNone(one["timetable"])
        self.assertEqual([d["id"] for d in self.days(service="freight.air")], [one["id"]])

    def test_another_places_timetables_cannot_be_reached(self):
        t = self.ferry()
        elsewhere = self.directory.add()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, elsewhere)
        self.assertEqual(self.op("schedules.timetable.list", place=elsewhere), [])
        with self.assertRaises(NotFound):
            self.op("schedules.timetable.update", {"id": str(t["id"]), "name": "Mine"}, place=elsewhere)
        d = self.days(0)[0]
        with self.assertRaises(NotFound):
            self.op("schedules.departure.update", {"id": str(d["id"]), "status": "cancelled"}, place=elsewhere)
