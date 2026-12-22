from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.kernel.models import OutboxEvent

from siliconie.positions.application import personal
from siliconie.positions.domain import rules
from siliconie.positions.domain.errors import Refused, Rejected
from siliconie.positions.interface import api as positions

from support import PositionsTestCase


class Layers(LayerTests):
    package = "siliconie.positions"


class Attacks(AttackTests):
    packages = ["positions"]


class Rules(SimpleTestCase):
    def test_roles_pay_and_loops(self):
        self.assertEqual(rules.roles(["clerk", "clerk", "manager"]), ["clerk", "manager"])
        for wrong in (["Clerk"], ["a b"], [f"r{i}" for i in range(11)]):
            with self.assertRaises(Rejected):
                rules.roles(wrong)
        with self.assertRaises(Rejected):
            rules.pay("1.005", "pay_min")
        boss = {"b": "c", "c": "a"}
        with self.assertRaises(Refused):
            rules.no_loop("a", "b", boss.get)
        rules.no_loop("a", "c", {"c": None}.get)


class Base(PositionsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.accountant = self.act("job.create", {"title": "Accountant", "family": "Finance", "level": "Senior",
                                                  "pay_min": "1500000", "pay_max": "2500000", "currency": "tzs"})
        self.director = self.act("job.create", {"title": "Finance director"})
        self.top = self.act("position.create", {"job": self.director["id"], "roles": ["owner"]})

    def act(self, operation, data, by=None):
        return self.call(f"positions.{operation}", data, by or self.boss, self.shop)


class Jobs(Base):
    def test_jobs_and_their_pay(self):
        self.assertEqual((self.accountant["currency"], self.accountant["pay_min"]), ("TZS", "1500000.00"))
        for bad in ({"title": ""}, {"title": "X", "pay_min": "10", "pay_max": "5", "currency": "TZS"},
                    {"title": "X", "pay_min": "10"}, {"title": "X", "currency": "shillings"}):
            with self.assertRaises(Invalid, msg=bad):
                self.act("job.create", bad)
        self.act("job.update", {"id": self.director["id"], "archived": True})
        with self.assertRaises(Conflict):
            self.act("position.create", {"job": self.director["id"]})
        self.assertEqual([j["title"] for j in self.act("job.list", {"family": "finance"})["items"]], ["Accountant"])


class Positions(Base):
    def test_a_chart_with_lines_and_vacancies(self):
        two = self.act("position.create", {"job": self.accountant["id"], "reports_to": self.top["id"],
                                           "headcount": 2, "roles": ["manager"], "cost_centre": "FIN-01"})
        self.assertEqual((two["title"], two["vacant"], two["roles"], two["level"]), ("Accountant", 2, ["manager"],
                                                                                    "Senior"))
        clerk = self.act("position.create", {"job": self.accountant["id"], "title": "Junior accountant",
                                             "reports_to": two["id"]})
        chart = self.act("chart.show", {})["items"]
        self.assertEqual([chart[0]["title"], chart[0]["reports"][0]["title"],
                          chart[0]["reports"][0]["reports"][0]["title"]],
                         ["Finance director", "Accountant", "Junior accountant"])
        shown = self.act("position.show", {"id": clerk["id"]})
        self.assertEqual([x["title"] for x in shown["line"]], ["Accountant", "Finance director"])
        self.assertEqual(self.act("position.show", {"id": two["id"]})["reports"][0]["id"], clerk["id"])
        with self.assertRaises(Conflict):
            self.act("position.update", {"id": self.top["id"], "reports_to": clerk["id"]})
        self.assertEqual(str(positions.reports_to(clerk["id"])), two["id"])
        self.assertEqual(len(self.act("position.list", {"vacant": True})["items"]), 3)

    def test_changes_are_told_and_closed_ones_leave_the_chart(self):
        p = self.act("position.create", {"job": self.accountant["id"]})
        self.act("position.update", {"id": p["id"], "roles": ["manager", "support"]})
        told = OutboxEvent.objects.filter(name="positions.position.changed").last()
        self.assertEqual(told.payload["roles"], ["manager", "support"])
        before = OutboxEvent.objects.filter(name="positions.position.changed").count()
        self.act("position.update", {"id": p["id"], "cost_centre": "X"})  # nothing holders follow
        self.assertEqual(OutboxEvent.objects.filter(name="positions.position.changed").count(), before)
        self.act("position.update", {"id": p["id"], "status": "closed"})
        self.assertNotIn(p["id"], [x["id"] for x in self.act("chart.show", {})["items"]])
        self.assertEqual(self.act("position.list", {"status": "closed"})["items"][0]["id"], p["id"])
        self.act("position.update", {"id": p["id"], "reports_to": self.top["id"]})
        self.assertIsNone(self.act("position.update", {"id": p["id"], "top": True})["reports_to"])

    def test_what_is_refused(self):
        other, other_shop = self.owner("Other")
        theirs = self.call("positions.job.create", {"title": "Theirs"}, other, other_shop)
        for bad in ({"job": theirs["id"]}, {"job": self.accountant["id"], "headcount": 0},
                    {"job": self.accountant["id"], "roles": ["Not A Code"]},
                    {"job": self.accountant["id"], "unit": str(other_shop.id if hasattr(other_shop, "id")
                                                               else self.id_of(other_shop))}):
            with self.assertRaises((Invalid, NotFound), msg=bad):
                self.act("position.create", bad)
        with self.assertRaises(NotFound):
            self.call("positions.position.show", {"id": self.top["id"]}, other, other_shop)


class Paths(Base):
    def test_career_paths_and_successors(self):
        p = self.act("position.create", {"job": self.accountant["id"], "reports_to": self.top["id"]})
        path = self.act("path.add", {"start": p["id"], "to": self.top["id"], "note": "After 3 years"})
        self.assertEqual(self.act("path.add", {"start": p["id"], "to": self.top["id"]})["id"], path["id"])
        with self.assertRaises(Invalid):
            self.act("path.add", {"start": p["id"], "to": p["id"]})
        self.assertEqual(self.act("position.show", {"id": p["id"]})["leads_to"][0]["title"], "Finance director")
        asha = self.person("Asha")
        stranger = self.person("Stranger")
        self.join(asha, self.shop)
        with self.assertRaises(Invalid):
            self.act("successor.name", {"position": self.top["id"], "person": str(stranger.id)})
        named = self.act("successor.name", {"position": self.top["id"], "person": str(asha.id), "readiness": "now"})
        again = self.act("successor.name", {"position": self.top["id"], "person": str(asha.id),
                                            "readiness": "3_years", "note": "Needs a CPA"})
        self.assertEqual((again["id"], again["readiness"]), (named["id"], "3_years"))
        self.assertEqual(self.act("position.show", {"id": self.top["id"]})["successors"][0]["name"], "Asha")
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, asha.id)["named_successor_for"][0]["note"], "Needs a CPA")
            self.assertEqual(personal.erase(ctx, asha.id), 1)
        self.act("path.remove", {"id": path["id"]})
        self.assertEqual(self.act("position.show", {"id": p["id"]})["leads_to"], [])


class Access(Base):
    def test_managers_read_members_see_the_chart_only(self):
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        with self.assertRaises(Forbidden):
            self.call("positions.position.list", {}, clerk, self.shop)
        seen = self.call("positions.chart.view", {}, clerk, self.shop, audience="member")["items"][0]
        self.assertNotIn("roles", seen)
        self.assertEqual(seen["title"], "Finance director")
        self.grant(clerk, "manager", self.shop)
        shown = self.call("positions.position.show", {"id": self.top["id"]}, clerk, self.shop)
        self.assertNotIn("successors", shown)
        with self.assertRaises(Forbidden):
            self.call("positions.job.create", {"title": "Mine"}, clerk, self.shop)
