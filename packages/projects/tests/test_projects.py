from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import ProjectsTestCase


class Layers(LayerTests):
    package = "siliconie.projects"


class Attacks(AttackTests):
    packages = ["projects"]


class ProjectTests(ProjectsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.firm = self.owner("Boss")
        self.lead, self.dev, self.watcher = self.person("Lead"), self.person("Dev"), self.person("Watcher")
        for p in (self.lead, self.dev, self.watcher):
            self.join(p, self.firm)

    def manage(self, op, data=None):
        return self.call(op, data, self.boss, self.firm)

    def team(self, op, data=None, who=None):
        return self.call(op, data, who or self.lead, self.firm, audience="member")

    def start(self, **extra):
        p = self.manage("projects.project.create", {"name": "New website", "lead": str(self.lead.id),
                                                    "budget": "1000000", **extra})
        self.team("projects.team.add", {"project": p["id"], "person": str(self.dev.id)})
        self.team("projects.team.add", {"project": p["id"], "person": str(self.watcher.id), "role": "viewer"})
        return p

    def test_a_project_runs_its_tasks_through_tasks_and_counts_its_progress(self):
        p = self.start()
        self.assertTrue(Notification.objects.filter(recipient_id=self.dev.id,
                                                    title__startswith="You joined the project").exists())
        scope = {"scope_kind": "projects.project", "scope_id": p["id"]}
        design = self.call("tasks.work.create", {"title": "Design", **scope, "assignees": [str(self.dev.id)]},
                           self.lead, self.firm, audience="member")
        self.call("tasks.work.create", {"title": "Build", **scope}, self.dev, self.firm, audience="member")
        with self.assertRaises(Conflict):  # viewers follow along but don't change tasks
            self.call("tasks.work.create", {"title": "Mine", **scope}, self.watcher, self.firm, audience="member")
        board = self.call("tasks.work.board", scope, self.watcher, self.firm, audience="member")
        self.assertEqual(len(board["columns"][0]["tasks"]), 2)

        self.call("tasks.work.update", {"id": design["id"], "status": "done"}, self.dev, self.firm,
                  audience="member")
        self.call("tasks.work.log", {"task": design["id"], "minutes": 90}, self.dev, self.firm, audience="member")
        shown = self.team("projects.mine.show", {"id": p["id"]}, self.dev)
        self.assertEqual((shown["progress"], shown["tasks"]["done"], shown["hours"], shown["my_role"]),
                         (50, 1, 1.5, "member"))
        self.assertEqual(sorted(m["role"] for m in shown["team"]), ["lead", "member", "viewer"])
        mine = self.team("projects.mine.list", {}, self.watcher)["items"]
        self.assertEqual([x["my_role"] for x in mine], ["viewer"])

    def test_leads_run_the_project_and_members_raise_risks(self):
        p = self.start()
        stone = self.team("projects.team.milestone_add", {"project": p["id"], "title": "Launch"})
        with self.assertRaises(Conflict) as lead_only:
            self.team("projects.team.milestone_add", {"project": p["id"], "title": "Mine"}, self.dev)
        self.assertEqual(lead_only.exception.code, "not_a_lead")
        self.team("projects.team.milestone_update", {"id": stone["id"], "status": "reached"})
        self.assertTrue(Notification.objects.filter(recipient_id=self.dev.id,
                                                    title__startswith="Milestone reached").exists())

        issue = self.team("projects.team.risk_raise", {"project": p["id"], "title": "Host is slow", "kind": "issue",
                                                       "impact": "high"}, self.dev)
        self.assertTrue(Notification.objects.filter(recipient_id=self.lead.id,
                                                    title__startswith="New issue").exists())
        with self.assertRaises(Conflict):
            self.team("projects.team.risk_raise", {"project": p["id"], "title": "x"}, self.watcher)
        done = self.team("projects.team.risk_update", {"id": issue["id"], "status": "resolved"}, self.dev)
        self.assertIsNotNone(done["resolved_at"])
        with self.assertRaises(Invalid) as bad:
            self.team("projects.team.risk_raise", {"project": p["id"], "title": "y", "impact": "huge"}, self.dev)
        self.assertEqual(bad.exception.fields, {"impact": "invalid_severity"})

        with self.assertRaises(Conflict) as last:
            self.manage("projects.member.remove", {"project": p["id"], "person": str(self.lead.id)})
        self.assertEqual(last.exception.code, "last_lead")
        stranger = self.person("Stranger")
        self.join(stranger, self.firm)
        with self.assertRaises(NotFound):
            self.team("projects.mine.show", {"id": p["id"]}, stranger)

    def test_spending_is_kept_against_the_budget_and_closing_stops_changes(self):
        p = self.start()
        self.team("projects.team.cost_add", {"project": p["id"], "description": "Hosting", "amount": "400000"})
        self.manage("projects.cost.add", {"project": p["id"], "description": "Design", "amount": "700000"})
        money = self.manage("projects.project.show", {"id": p["id"]})["budget"]
        self.assertEqual((money["spent"], money["left"], money["over"]), ("1100000.00", "-100000.00", True))
        with self.assertRaises(Conflict):
            self.team("projects.team.cost_list", {"project": p["id"]}, self.dev)

        done = self.team("projects.mine.update", {"id": p["id"], "status": "completed"})
        self.assertIsNotNone(done["closed_at"])
        self.assertTrue(Notification.objects.filter(recipient_id=self.dev.id, title__endswith="is complete").exists())
        with self.assertRaises(Conflict):
            self.manage("projects.project.update", {"id": p["id"], "name": "Renamed"})
        with self.assertRaises(Conflict):  # nobody changes tasks of a closed project
            self.call("tasks.work.create", {"title": "Late", "scope_kind": "projects.project", "scope_id": p["id"]},
                      self.dev, self.firm, audience="member")
        self.assertEqual(self.manage("projects.project.update", {"id": p["id"], "status": "active"})["status"],
                         "active")
        with self.assertRaises(Invalid) as dates:
            self.manage("projects.project.update", {"id": p["id"], "start_on": "2027-02-01", "end_on": "2027-01-01"})
        self.assertEqual(dates.exception.fields, {"end_on": "ends_before_it_starts"})

    def test_personal_data_takes_someone_off_teams(self):
        p = self.start()
        self.team("projects.team.risk_raise", {"project": p["id"], "title": "Budget", "owner": str(self.dev.id)})
        from siliconie.projects.application import personal

        self.assertEqual(personal.export(None, self.dev.id)["projects"][0]["role"], "member")
        self.assertEqual(personal.erase(None, self.dev.id), 2)
        shown = self.manage("projects.project.show", {"id": p["id"]})
        self.assertNotIn(str(self.dev.id), [str(m["person"]) for m in shown["team"]])
        self.assertIsNone(shown["risks"][0]["owner"])
