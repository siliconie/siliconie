from datetime import datetime, timedelta, timezone
from unittest import mock
from uuid import uuid4

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.roster.interface import api as roster
from siliconie.roster.interface.manage import KEEP, READ
from siliconie.roster.interface.member import MINE

MONDAY = datetime(2026, 12, 14, 5, 0, tzinfo=timezone.utc)  # 08:00 in Dar es Salaam


class Layers(LayerTests):
    package = "siliconie.roster"


class Attacks(AttackTests):
    packages = ["roster"]


class Roster(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, self.place)
        self.members = set()
        patcher = mock.patch("siliconie.container.interface.api.is_member",
                             side_effect=lambda person, place, **_: (person, place) in self.members)
        patcher.start()
        self.addCleanup(patcher.stop)

    def op(self, operation, data=None, place=None, token=None):
        return self.call(operation, data, token=token or self.token, container=place or self.place).data

    def hire(self, name="Baraka", skills=("driver", "motorcycle")):
        person = uuid4()
        self.members.add((person, self.place.id))
        return person, self.op("roster.crew.add", {"person": str(person), "name": name, "skills": list(skills)})

    def test_a_place_keeps_its_crew_and_their_skills(self):
        _, baraka = self.hire()
        _, neema = self.hire("Neema", ["captain"])
        self.assertEqual(baraka["skills"], ["driver", "motorcycle"])
        self.assertEqual([c["name"] for c in self.op("roster.crew.list")], ["Baraka", "Neema"])
        self.assertEqual([c["name"] for c in self.op("roster.crew.list", {"skill": "captain"})], ["Neema"])
        self.op("roster.crew.update", {"id": str(neema["id"]), "active": False})
        self.assertEqual([c["name"] for c in self.op("roster.crew.list")], ["Baraka"])
        self.assertEqual(len(self.op("roster.crew.list", {"inactive": True})), 2)

    def test_only_members_join_once_and_come_back(self):
        with self.assertRaises(Conflict) as caught:
            self.op("roster.crew.add", {"person": str(uuid4()), "name": "Stranger"})
        self.assertEqual(caught.exception.code, "crew_not_a_member")
        person, baraka = self.hire()
        with self.assertRaises(Conflict) as caught:
            self.op("roster.crew.add", {"person": str(person)})
        self.assertEqual(caught.exception.code, "crew_already")
        self.op("roster.crew.update", {"id": str(baraka["id"]), "active": False})
        back = self.op("roster.crew.add", {"person": str(person), "phone": "0713"})
        self.assertEqual((back["id"], back["active"], back["phone"]), (baraka["id"], True, "0713"))
        with self.assertRaises(Invalid):
            self.op("roster.crew.update", {"id": str(baraka["id"]), "skills": ["Driver!"]})

    def test_shifts_do_not_overlap_and_are_found_by_time(self):
        _, baraka = self.hire()
        day = {"crew": str(baraka["id"]), "starts_at": MONDAY.isoformat(),
               "ends_at": (MONDAY + timedelta(hours=8)).isoformat()}
        first = self.op("roster.shift.add", {**day, "asset": str(uuid4()), "note": "Kariakoo runs"})
        with self.assertRaises(Conflict) as caught:
            self.op("roster.shift.add", {**day, "starts_at": (MONDAY + timedelta(hours=7)).isoformat(),
                                         "ends_at": (MONDAY + timedelta(hours=9)).isoformat()})
        self.assertEqual(caught.exception.code, "shift_overlaps")
        later = self.op("roster.shift.add", {**day, "starts_at": (MONDAY + timedelta(hours=8)).isoformat(),
                                             "ends_at": (MONDAY + timedelta(hours=12)).isoformat()})
        for wrong in ({"ends_at": MONDAY.isoformat()}, {"ends_at": (MONDAY + timedelta(hours=25)).isoformat()}):
            with self.assertRaises(Invalid):
                self.op("roster.shift.add", {**day, "starts_at": (MONDAY - timedelta(days=2)).isoformat(),
                                             **{"starts_at": MONDAY.isoformat(), **wrong}})
        found = self.op("roster.shift.list", {"start": MONDAY.isoformat(),
                                              "end": (MONDAY + timedelta(days=1)).isoformat()})
        self.assertEqual([x["id"] for x in found], [first["id"], later["id"]])
        self.assertEqual(str(roster.on_shift(baraka["id"], MONDAY + timedelta(hours=3))["id"]), str(first["id"]))
        self.op("roster.shift.cancel", {"id": str(first["id"])})
        self.assertIsNone(roster.on_shift(baraka["id"], MONDAY + timedelta(hours=3)))
        self.op("roster.shift.add", day)  # the cancelled one no longer holds the time

    def test_people_see_their_own_shifts(self):
        token, who = self.auth.issue()
        person = who.id
        self.grants.grant(who, MINE, self.place)
        self.members.add((person, self.place.id))
        crew = self.op("roster.crew.add", {"person": str(person), "name": "Asha"})
        self.op("roster.shift.add", {"crew": str(crew["id"]), "starts_at": MONDAY.isoformat(),
                                     "ends_at": (MONDAY + timedelta(hours=4)).isoformat()})
        mine = self.op("roster.shift.mine", {"start": (MONDAY - timedelta(days=1)).isoformat()}, token=token)
        self.assertEqual([x["place"] for x in mine], [str(self.place.id)])

    def test_another_places_crew_cannot_be_reached(self):
        _, baraka = self.hire()
        elsewhere = self.directory.add()
        for p in (KEEP, READ):
            self.grants.grant(self.boss, p, elsewhere)
        self.assertEqual(self.op("roster.crew.list", place=elsewhere), [])
        for op, data in (("roster.crew.update", {"id": str(baraka["id"]), "name": "Mine"}),
                         ("roster.shift.add", {"crew": str(baraka["id"]), "starts_at": MONDAY.isoformat(),
                                               "ends_at": (MONDAY + timedelta(hours=1)).isoformat()})):
            with self.assertRaises(NotFound):
                self.op(op, data, place=elsewhere)
