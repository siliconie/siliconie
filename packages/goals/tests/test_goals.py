from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.goals.application import personal
from siliconie.goals.domain import rules
from siliconie.goals.domain.entities import Measure
from siliconie.goals.interface import api as goals

from support import GoalsTestCase


class Layers(LayerTests):
    package = "siliconie.goals"


class Attacks(AttackTests):
    packages = ["goals"]


class Rules(SimpleTestCase):
    def test_measures(self):
        sales = Measure(id=None, goal_id=None, title="Sales", start=Decimal(100), target=Decimal(200),
                        current=Decimal(150))
        self.assertEqual(rules.measured(sales), Decimal("50.0"))
        down = Measure(id=None, goal_id=None, title="Complaints", start=Decimal(40), target=Decimal(10),
                       current=Decimal(25))
        self.assertEqual(rules.measured(down), Decimal("50.0"))
        sales.current = Decimal(500)
        self.assertEqual(rules.measured(sales), Decimal("100.0"))
        self.assertEqual(rules.weighted([(Decimal(100), Decimal(3)), (Decimal(0), Decimal(1))]), Decimal("75.0"))


class Base(GoalsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha, self.juma = self.person("Asha"), self.person("Juma")
        lead = self.call("positions.job.create", {"title": "Head"}, self.boss, self.shop)
        job = self.call("positions.job.create", {"title": "Clerk"}, self.boss, self.shop)
        head = self.call("positions.position.create", {"job": lead["id"]}, self.boss, self.shop)
        desk = self.call("positions.position.create", {"job": job["id"], "reports_to": head["id"]}, self.boss,
                         self.shop)
        self.call("employment.hire", {"person": str(self.asha.id), "position": head["id"]}, self.boss, self.shop)
        self.call("employment.hire", {"person": str(self.juma.id), "position": desk["id"]}, self.boss, self.shop)

    def act(self, operation, data, by=None, place=None):
        return self.call(f"goals.{operation}", data, by or self.boss, place or self.shop)

    def me(self, operation, data, who):
        return self.call(f"goals.{operation}", data, who, self.shop, audience="member")


class Setting(Base):
    def test_a_member_proposes_and_the_manager_agrees(self):
        top = self.act("goal.create", {"title": "Grow sales 20%", "visibility": "place"})
        self.assertEqual(top["status"], "active")
        g = self.me("mine.create", {"title": "Open 30 new accounts", "parent": str(top["id"]),
                                    "due_on": "2027-03-31"}, self.juma)
        self.assertEqual((g["status"], g["parent_title"]), ("draft", "Grow sales 20%"))
        self.me("mine.measure.add", {"goal": str(g["id"]), "title": "Accounts", "target": "30"}, self.juma)
        self.me("mine.propose", {"id": str(g["id"])}, self.juma)
        self.assertTrue(Notification.objects.filter(type="goals.goal", recipient_id=self.asha.id).exists())
        with self.assertRaises(Conflict):  # proposed: no longer the member's to change
            self.me("mine.update", {"id": str(g["id"]), "title": "Open 5"}, self.juma)
        with self.assertRaises(Invalid):
            self.me("team.send_back", {"id": str(g["id"]), "note": ""}, self.asha)
        self.assertEqual([x["title"] for x in self.me("team.list", {}, self.asha)["items"]],
                         ["Open 30 new accounts"])
        agreed = self.me("team.agree", {"id": str(g["id"])}, self.asha)
        self.assertEqual((agreed["status"], agreed["agreed_by_name"]), ("active", "Asha"))
        self.assertTrue(Notification.objects.filter(type="goals.goal", recipient_id=self.juma.id).exists())

        m = self.me("mine.show", {"id": str(g["id"])}, self.juma)["measures"][0]
        shown = self.me("mine.checkin", {"goal": str(g["id"]), "values": [{"measure": str(m["id"]), "value": "15"}],
                                         "confidence": "at_risk", "note": "Slow month"}, self.juma)
        self.assertEqual((shown["progress"], shown["confidence"], shown["checkins"][0]["note"]),
                         ("50.0", "at_risk", "Slow month"))
        self.assertEqual(self.act("goal.show", {"id": str(top["id"])})["progress"], "50.0")  # rolled up
        with self.assertRaises(Conflict):
            self.me("mine.close", {"id": str(g["id"]), "status": "dropped"}, self.juma)
        self.me("mine.close", {"id": str(g["id"]), "status": "done"}, self.juma)
        found = goals.of_person(self.id_of(self.shop), self.juma.id, date(2027, 1, 1), date(2027, 12, 31))
        self.assertEqual([(x["title"], x["status"]) for x in found], [("Open 30 new accounts", "done")])

    def test_who_sees_and_changes_what(self):
        g = self.me("mine.create", {"title": "Learn bookkeeping", "manual": True}, self.juma)
        other = self.person("Other")
        self.join(other, self.shop)
        with self.assertRaises(NotFound):
            self.me("mine.show", {"id": str(g["id"])}, other)
        with self.assertRaises(NotFound):
            self.me("team.agree", {"id": str(g["id"])}, other)
        self.me("mine.propose", {"id": str(g["id"])}, self.juma)
        with self.assertRaises(Conflict):
            self.me("team.agree", {"id": str(g["id"])}, self.juma)
        with self.assertRaises(Invalid):
            self.me("mine.create", {"title": "For the boss", "person": str(self.boss.id)}, self.asha)
        set_for = self.me("mine.create", {"title": "Weekly stock count", "person": str(self.juma.id)}, self.asha)
        self.assertEqual(set_for["status"], "active")
        self.me("mine.checkin", {"goal": str(set_for["id"]), "progress": "40"}, self.juma)
        with self.assertRaises(Forbidden):
            self.call("goals.goal.list", {}, self.juma, self.shop)

    def test_managers_only_where_the_place_says_so(self):
        self.act("goal.create", {"title": "A"})  # staff can still set them
        self.call("kernel.settings.set", {"key": "goals.self_set", "value": False}, self.boss, self.shop)
        with self.assertRaises(Conflict):
            self.me("mine.create", {"title": "My own"}, self.juma)


class Tree(Base):
    def test_goals_serve_goals_in_places_above(self):
        from siliconie.container.application import kinds
        kinds.ensure("team", "Team", parents=["organisation", "team"])
        company = self.act("goal.create", {"title": "Be the top shop in Dar", "visibility": "place"})
        branch = self.call("container.child.create", {"kind": "team", "name": "Mbezi branch"}, self.boss, self.shop)
        local = self.act("goal.create", {"title": "Mbezi sells 10M", "parent": str(company["id"])}, place=branch)
        self.assertEqual(local["parent_place"], "Boss Co")
        with self.assertRaises(Invalid):
            self.act("goal.update", {"id": str(company["id"]), "parent": str(local["id"])})  # a loop
        under = self.act("goal.create", {"title": "Two", "parent": str(company["id"])})
        self.act("measure.add", {"goal": str(under["id"]), "title": "Done?", "kind": "done", "current": "1"})
        self.assertEqual(self.act("goal.show", {"id": str(company["id"])})["progress"], "50.0")
        with self.assertRaises(Conflict):
            self.act("goal.remove", {"id": str(company["id"])})
        tree = self.act("tree.show", {})["items"]
        self.assertEqual([(t["title"], [u["title"] for u in t["under"]]) for t in tree],
                         [("Be the top shop in Dar", ["Two"])])

    def test_a_person_s_data(self):
        g = self.me("mine.create", {"title": "Mine", "person": str(self.juma.id)}, self.asha)
        self.me("mine.checkin", {"goal": str(g["id"]), "progress": "10", "note": "Started"}, self.juma)
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.juma.id)["checkins"][0]["note"], "Started")
            personal.erase(ctx, self.juma.id)
            self.assertEqual(personal.export(ctx, self.juma.id)["checkins"][0]["note"], "")
