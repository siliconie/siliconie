from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import GroupsTestCase


class Layers(LayerTests):
    package = "siliconie.groups"


class Attacks(AttackTests):
    packages = ["groups"]


class Grouping(GroupsTestCase):
    def setUp(self):
        super().setUp()
        self.pastor, self.church = self.owner("Pastor")
        self.people = {}
        for name in ("Asha", "Baraka", "Chausiku", "Daudi"):
            self.people[name] = self.person(name)
            self.join(self.people[name], self.church)
        self.cell = self.manage("group.set", {"name": "Sinza cell", "kind": "cell", "joining": "request",
                                              "meets": "Wednesdays 18:00", "capacity": 3})
        self.manage("member.add", {"group": self.cell["id"], "person": str(self.people["Asha"].id), "role": "leader"})

    def manage(self, op, data):
        return self.call(f"groups.{op}", data, self.pastor, self.church)

    def member(self, name, op, data):
        return self.call(f"groups.{op}", data, self.people[name], self.church, audience="member")

    def told(self, name, title):
        return Notification.objects.filter(recipient_id=self.people[name].id, title=title).exists()

    def test_joining_by_request_and_leaders_running_their_group(self):
        self.assertEqual([g["name"] for g in self.member("Baraka", "list", {})["items"]], ["Sinza cell"])
        asked = self.member("Baraka", "join", {"id": self.cell["id"]})
        self.assertEqual(asked["status"], "requested")
        self.assertTrue(self.told("Asha", "Someone asked to join Sinza cell"))
        with self.assertRaises(Conflict):
            self.member("Baraka", "join", {"id": self.cell["id"]})
        with self.assertRaises(Forbidden):  # only leaders answer
            self.member("Chausiku", "led.answer", {"group": self.cell["id"], "person": str(self.people["Baraka"].id),
                                                   "accept": True})
        self.member("Asha", "led.answer", {"group": self.cell["id"], "person": str(self.people["Baraka"].id),
                                           "accept": True})
        self.assertTrue(self.told("Baraka", "You're in Sinza cell"))
        self.member("Asha", "led.add", {"group": self.cell["id"], "person": str(self.people["Chausiku"].id)})
        with self.assertRaises(Conflict) as err:  # capacity 3
            self.member("Asha", "led.add", {"group": self.cell["id"], "person": str(self.people["Daudi"].id)})
        self.assertEqual(err.exception.code, "group_is_full")
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid):
            self.manage("member.add", {"group": self.cell["id"], "person": str(stranger.id)})
        self.assertEqual(self.call("groups.list", {}, stranger, self.church, audience="member")["items"], [])
        self.member("Chausiku", "leave", {"id": self.cell["id"]})
        shown = self.member("Asha", "led.show", {"id": self.cell["id"]})
        self.assertEqual(sorted(p["role"] for p in shown["people"]), ["leader", "member"])
        closed = self.manage("group.set", {"name": "Elders", "joining": "closed"})
        with self.assertRaises(Conflict):
            self.member("Daudi", "join", {"id": closed["id"]})
        with self.assertRaises(Invalid):
            inner = self.manage("group.set", {"name": "A", "parent": closed["id"]})
            deeper = self.manage("group.set", {"name": "B", "parent": inner["id"]})
            self.manage("group.set", {"name": "C", "parent": deeper["id"]})

    def test_meetings_attendance_and_who_keeps_missing(self):
        for name in ("Baraka", "Chausiku"):
            self.manage("member.add", {"group": self.cell["id"], "person": str(self.people[name].id)})
        asha, baraka, chausiku = (str(self.people[n].id) for n in ("Asha", "Baraka", "Chausiku"))
        today = timezone.now().date()
        for days, marks in ((14, {asha: "present", baraka: "present"}), (7, {asha: "present", chausiku: "excused"}),
                            (0, {asha: "present"})):
            self.member("Asha", "led.meeting.record", {"group": self.cell["id"], "attendance": marks, "adults": 6,
                                                       "visitors": 1,
                                                       "held_on": (today - timedelta(days=days)).isoformat()})
        missing = self.manage("missing", {"group": self.cell["id"], "times": 2})["items"]
        self.assertEqual([m["person"] for m in missing], [baraka])  # Chausiku was excused once
        summary = self.manage("group.show", {"id": self.cell["id"]})["summary"]
        self.assertEqual((summary["members"], summary["meetings"], summary["average_headcount"]), (3, 3, 7))
        self.assertEqual(summary["attendance_rate"], 44)  # 4 present of 9 marks
        with self.assertRaises(Invalid):
            self.member("Asha", "led.meeting.record", {"group": self.cell["id"],
                                                       "held_on": (today + timedelta(days=2)).isoformat()})
        with self.assertRaises(Forbidden):
            self.member("Baraka", "led.meeting.record", {"group": self.cell["id"]})
        last = self.manage("meeting.list", {"group": self.cell["id"]})["items"][0]
        fixed = self.manage("meeting.correct", {"id": last["id"], "attendance": {asha: "present", baraka: "present"}})
        self.assertEqual(fixed["present"], 2)
        boss, other = self.owner("Other pastor")
        with self.assertRaises(NotFound):
            self.call("groups.group.show", {"id": self.cell["id"]}, boss, other)
