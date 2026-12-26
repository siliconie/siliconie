from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import DefectsTestCase


class Layers(LayerTests):
    package = "siliconie.defects"


class Attacks(AttackTests):
    packages = ["defects"]


class Snagging(DefectsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.firm = self.owner("Jenga")
        self.clerk = self.person("Rehema")
        self.join(self.clerk, self.firm)
        self.grant(self.clerk, "defects_clerk", self.firm)
        self.fundi = self.person("Fundi")
        self.join(self.fundi, self.firm)
        self.tenant = self.person("Tenant")
        self.join(self.tenant, self.firm)
        self.block = {"kind": "projects.project", "id": str(self.firm["id"])}
        self.today = timezone.localdate(timezone=ZoneInfo("Africa/Dar_es_Salaam"))

    def do(self, op, data, who=None):
        return self.call(f"defects.{op}", data, who or self.clerk, self.firm)

    def mine(self, op, data, who):
        return self.call(f"defects.mine.{op}", data, who, self.firm, audience="member")

    def test_raised_fixed_checked_and_closed(self):
        d = self.mine("raise", {"title": "Leaking tap", "location": "Flat 4B kitchen", "trade": "Plumbing",
                                "priority": "high", "about": self.block}, self.tenant)
        self.assertTrue(d["number"].startswith("DEF-"))
        self.assertEqual((d["trade"], d["in_liability"]), ("plumbing", None))
        given = self.do("defect.assign", {"id": d["id"], "assignee": str(self.fundi.id),
                                          "due_on": (self.today + timedelta(days=3)).isoformat()})
        self.assertEqual(given["assignee"], str(self.fundi.id))
        self.assertTrue(Notification.objects.filter(recipient_id=self.fundi.id,
                                                    title__startswith="Defect for you").exists())
        theirs = self.mine("list", None, self.fundi)["items"]
        self.assertEqual([(x["id"], x["mine_to_fix"]) for x in theirs], [(d["id"], True)])
        fixed = self.mine("fix", {"id": d["id"], "note": "New washer fitted"}, self.fundi)
        self.assertEqual(fixed["status"], "fixed")
        self.assertTrue(Notification.objects.filter(recipient_id=self.tenant.id,
                                                    title__startswith="Defect fixed").exists())
        closed = self.do("defect.check", {"id": d["id"]})
        self.assertEqual((closed["status"], closed["closed_by"]), ("closed", str(self.clerk.id)))
        self.assertTrue(Notification.objects.filter(recipient_id=self.tenant.id,
                                                    title__startswith="Defect closed").exists())
        self.assertEqual([h["what"] for h in closed["history"]], ["raised", "assigned", "fixed", "closed"])
        with self.assertRaises(Conflict):
            self.mine("fix", {"id": d["id"], "note": "Again"}, self.fundi)

    def test_a_fixer_never_closes_and_a_poor_fix_is_reopened(self):
        d = self.do("defect.raise", {"title": "Cracked tile", "trade": "finishes"})
        self.do("defect.assign", {"id": d["id"], "assignee": str(self.fundi.id)})
        self.do("defect.fix", {"id": d["id"], "note": "Replaced"})
        with self.assertRaises(Conflict) as own:
            self.do("defect.check", {"id": d["id"]})
        self.assertEqual(own.exception.code, "check_someone_elses_fix")
        with self.assertRaises(Invalid):  # reopening says why
            self.call("defects.defect.check", {"id": d["id"], "ok": False}, self.boss, self.firm)
        back = self.call("defects.defect.check", {"id": d["id"], "ok": False, "note": "Colour doesn't match"},
                         self.boss, self.firm)
        self.assertEqual((back["status"], back["fixed_by"]), ("open", None))
        self.assertEqual(Notification.objects.filter(recipient_id=self.fundi.id,
                                                     title__startswith="Defect for you").count(), 2)

    def test_a_dispute_and_a_withdrawal(self):
        d = self.mine("raise", {"title": "Door sticks", "location": "Flat 2A"}, self.tenant)
        self.do("defect.assign", {"id": d["id"], "assignee": str(self.fundi.id)})
        out = self.mine("dispute", {"id": d["id"], "reason": "Tenant's own door, not ours"}, self.fundi)
        self.assertEqual(out["disputed"], "Tenant's own door, not ours")
        self.assertTrue(Notification.objects.filter(recipient_id=self.tenant.id,
                                                    title__startswith="Defect disputed").exists())
        listed = self.do("defect.list", {})
        self.assertEqual((listed["summary"]["disputed"], listed["summary"]["by_status"]), (1, {"open": 1}))
        gone = self.do("defect.withdraw", {"id": d["id"], "reason": "Not a defect"})
        self.assertEqual(gone["status"], "withdrawn")
        with self.assertRaises(Conflict):
            self.do("defect.assign", {"id": d["id"], "assignee": str(self.fundi.id)})
        with self.assertRaises(NotFound):  # only whoever it was given to disputes it
            self.mine("dispute", {"id": d["id"], "reason": "x"}, self.tenant)

    def test_the_liability_period(self):
        p = self.call("defects.period.set", {"about": self.block, "name": "Block A handover",
                                             "handed_over_on": (self.today - timedelta(days=10)).isoformat(),
                                             "months": 6}, self.boss, self.firm)
        handed = self.today - timedelta(days=10)
        self.assertEqual(p["ends_on"][:7], f"{(handed.month + 5) // 12 + handed.year}-{(handed.month + 5) % 12 + 1:02d}")
        inside = self.do("defect.raise", {"title": "Paint peeling", "about": self.block})
        self.assertTrue(inside["in_liability"])
        self.call("defects.period.set", {"id": p["id"], "handed_over_on": "2020-01-31", "months": 1}, self.boss,
                  self.firm)
        late = self.do("defect.raise", {"title": "Roof leak", "about": self.block})
        self.assertFalse(late["in_liability"])
        periods = self.do("period.list", {})["items"]
        self.assertEqual((periods[0]["ends_on"], periods[0]["days_left"], periods[0]["open_defects"]),
                         ("2020-02-29", 0, 2))
        with self.assertRaises(Conflict):
            self.call("defects.period.set", {"about": self.block, "name": "Again"}, self.boss, self.firm)
        with self.assertRaises(Forbidden):
            self.do("period.set", {"about": {"kind": "x", "id": str(self.firm["id"])}, "name": "No"})

    def test_lists_and_what_they_refuse(self):
        a = self.do("defect.raise", {"title": "Socket loose", "trade": "electrical", "priority": "urgent"})
        self.do("defect.raise", {"title": "Socket dead", "trade": "electrical"})
        self.do("defect.raise", {"title": "Window latch", "trade": "joinery", "priority": "low"})
        self.do("defect.assign", {"id": a["id"], "assignee": str(self.fundi.id)})
        out = self.do("defect.list", {})
        s = out["summary"]
        self.assertEqual((s["total"], s["unassigned"]), (3, 2))
        self.assertEqual(s["open_by_trade"], {"electrical": 2, "joinery": 1})
        self.assertEqual(s["open_by_priority"], {"low": 1, "medium": 1, "urgent": 1})
        only = self.do("defect.list", {"trade": "electrical", "assignee": str(self.fundi.id)})["items"]
        self.assertEqual([x["id"] for x in only], [a["id"]])
        for bad, field in (({"title": ""}, "title"), ({"title": "x", "priority": "asap"}, "priority"),
                           ({"title": "x", "about": {"kind": "x"}}, "about"),
                           ({"title": "x", "photos": ["no"]}, "photos")):
            with self.assertRaises(Invalid) as no:
                self.do("defect.raise", bad)
            self.assertIn(field, no.exception.fields)
        with self.assertRaises(Invalid) as past:
            self.do("defect.assign", {"id": a["id"], "assignee": str(self.fundi.id),
                                      "due_on": (self.today - timedelta(days=1)).isoformat()})
        self.assertEqual(past.exception.fields, {"due_on": "due_before_today"})

    def test_places_stay_apart(self):
        other, theirs = self.owner("Mjenzi")
        d = self.do("defect.raise", {"title": "Mine"})
        with self.assertRaises(NotFound):
            self.call("defects.defect.show", {"id": d["id"]}, other, theirs)
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid) as outsider:
            self.do("defect.assign", {"id": d["id"], "assignee": str(stranger.id)})
        self.assertEqual(outsider.exception.fields, {"assignee": "not_in_this_place"})
        with self.assertRaises(Forbidden):
            self.mine("raise", {"title": "Sneak"}, stranger)
        with self.assertRaises(Forbidden):
            self.call("defects.defect.list", {}, self.fundi, self.firm)

    def test_a_sites_summary_in_sitelogs_shows_its_defects(self):
        site = self.call("sitelogs.site.set", {"name": "Mikocheni"}, self.boss, self.firm)
        about = {"kind": "sitelogs.site", "id": site["id"]}
        a = self.do("defect.raise", {"title": "Crack", "about": about})
        self.do("defect.raise", {"title": "Leak", "about": about})
        self.do("defect.raise", {"title": "Not this site"})
        self.do("defect.assign", {"id": a["id"], "assignee": str(self.fundi.id)})
        self.mine("fix", {"id": a["id"], "note": "Filled"}, self.fundi)
        self.do("defect.check", {"id": a["id"]})
        out = self.call("sitelogs.log.list", {"site": site["id"]}, self.boss, self.firm)
        self.assertEqual(out["about"]["defects"], {"raised": 2, "closed": 1, "open": 1, "overdue": 0})
