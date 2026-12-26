from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import InspectionsTestCase

ITEMS = [{"key": "harness", "section": "Work at height", "question": "Harnesses worn", "weight": 3, "critical": True},
         {"key": "guardrails", "section": "Work at height", "question": "Guardrails in place", "weight": 2},
         {"key": "housekeeping", "question": "Walkways clear", "weight": 1},
         {"key": "signage", "question": "Safety signs up", "weight": 1}]


class Layers(LayerTests):
    package = "siliconie.inspections"


class Attacks(AttackTests):
    packages = ["inspections"]


class Inspecting(InspectionsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.firm = self.owner("Jenga")
        self.people = {}
        for name, role in (("Zawadi", "inspector"), ("Hamisi", "inspector")):
            p = self.person(name)
            self.join(p, self.firm)
            self.grant(p, role, self.firm)
            self.people[name] = p
        self.worker = self.person("Kombo")
        self.join(self.worker, self.firm)
        self.list = self.call("inspections.checklist.set", {"name": "Weekly safety walk", "items": ITEMS,
                                                           "pass_mark": 80}, self.boss, self.firm)
        self.today = timezone.localdate(timezone=ZoneInfo("Africa/Dar_es_Salaam"))

    def do(self, op, data, who="Zawadi"):
        return self.call(f"inspections.{op}", data, self.people[who], self.firm)

    def walk(self, answers, who="Zawadi"):
        x = self.do("inspection.start", {"checklist": self.list["id"], "subject": "Block B"}, who)
        self.do("inspection.answer", {"id": x["id"], "answers": answers}, who)
        return self.do("inspection.submit", {"id": x["id"]}, who)

    def test_a_scored_inspection_and_its_actions_followed_to_the_end(self):
        done = self.walk([{"key": "harness", "answer": "pass"}, {"key": "guardrails", "answer": "pass"},
                          {"key": "housekeeping", "answer": "fail", "note": "Rubble on stairs"},
                          {"key": "signage", "answer": "na"}])
        self.assertTrue(done["number"].startswith("INS-"))
        self.assertEqual((done["status"], done["score"], done["passed"]), ("submitted", 83.3, True))
        [act] = done["actions"]
        self.assertEqual(act["title"], "Walkways clear: Rubble on stairs")
        given = self.do("action.assign", {"id": act["id"], "owner": str(self.worker.id),
                                          "due_on": (self.today + timedelta(days=2)).isoformat()})
        self.assertEqual(given["owner"], str(self.worker.id))
        told = Notification.objects.filter(recipient_id=self.worker.id, type="inspections.action").first()
        self.assertIn("Action for you", told.title)
        mine = self.call("inspections.mine.actions", None, self.worker, self.firm, audience="member")["items"]
        self.assertEqual([a["id"] for a in mine], [act["id"]])
        fixed = self.call("inspections.mine.done", {"id": act["id"], "note": "Cleared"}, self.worker, self.firm,
                          audience="member")
        self.assertEqual(fixed["status"], "done")
        self.assertTrue(Notification.objects.filter(recipient_id=self.people["Zawadi"].id,
                                                    title__startswith="Action done").exists())
        ok = self.do("action.verify", {"id": act["id"]})
        self.assertEqual((ok["status"], ok["verified_by"]), ("verified", str(self.people["Zawadi"].id)))
        self.assertEqual(self.do("actions", {})["items"], [])
        with self.assertRaises(Conflict):
            self.do("inspection.answer", {"id": done["id"], "answers": [{"key": "signage", "answer": "pass"}]})

    def test_a_critical_fail_fails_whatever_the_score(self):
        out = self.walk([{"key": "harness", "answer": "fail", "note": "Two men without harness"},
                         {"key": "guardrails", "answer": "pass"}, {"key": "housekeeping", "answer": "pass"},
                         {"key": "signage", "answer": "pass"}])
        self.assertEqual((out["score"], out["critical_failed"], out["passed"]), (57.1, 1, False))
        self.assertTrue(out["actions"][0]["critical"])
        low = self.walk([{"key": "harness", "answer": "pass"}, {"key": "guardrails", "answer": "fail",
                                                                 "note": "Missing on level 3"},
                         {"key": "housekeeping", "answer": "fail", "note": "Messy"},
                         {"key": "signage", "answer": "pass"}])
        self.assertEqual((low["score"], low["passed"]), (57.1, False))
        listed = self.do("inspection.list", {"status": "submitted"})
        self.assertEqual((listed["submitted"], listed["passed"], listed["average_score"]), (2, 0, 57.1))

    def test_who_does_what(self):
        x = self.do("inspection.start", {"checklist": self.list["id"], "subject": "Block B"})
        with self.assertRaises(Forbidden) as theirs:
            self.do("inspection.answer", {"id": x["id"], "answers": [{"key": "harness", "answer": "pass"}]},
                    "Hamisi")
        self.assertEqual(theirs.exception.code, "not_your_inspection")
        with self.assertRaises(Conflict) as half:
            self.do("inspection.submit", {"id": x["id"]})
        self.assertEqual(half.exception.code, "inspection_not_finished")
        for bad, code in (([{"key": "harness", "answer": "maybe"}], "invalid_inspection_answer"),
                          ([{"key": "harness", "answer": "fail"}], "say_what_failed"),
                          ([{"key": "nope", "answer": "pass"}], "unknown_checklist_item")):
            with self.assertRaises(Invalid) as no:
                self.do("inspection.answer", {"id": x["id"], "answers": bad})
            self.assertEqual(no.exception.fields, {"answers": code})
        out = self.walk([{"key": "harness", "answer": "pass"}, {"key": "guardrails", "answer": "pass"},
                         {"key": "housekeeping", "answer": "fail", "note": "Rubble"},
                         {"key": "signage", "answer": "pass"}])
        act = out["actions"][0]
        self.do("action.done", {"id": act["id"], "note": "Swept"})
        with self.assertRaises(Conflict) as own:
            self.do("action.verify", {"id": act["id"]})
        self.assertEqual(own.exception.code, "verify_someone_elses_action")
        back = self.do("action.verify", {"id": act["id"], "ok": False, "note": "Still rubble by lift"}, "Hamisi")
        self.assertEqual((back["status"], back["note"]), ("open", "Reopened: Still rubble by lift"))
        with self.assertRaises(Invalid) as past:
            self.do("action.assign", {"id": act["id"], "owner": str(self.worker.id),
                                      "due_on": (self.today - timedelta(days=1)).isoformat()})
        self.assertEqual(past.exception.fields, {"due_on": "due_before_today"})
        with self.assertRaises(NotFound):
            self.call("inspections.mine.done", {"id": act["id"], "note": "Not mine"}, self.worker, self.firm,
                      audience="member")
        with self.assertRaises(Forbidden):
            self.do("checklist.set", {"name": "Mine"})

    def test_a_new_checklist_version_leaves_old_inspections_alone(self):
        x = self.do("inspection.start", {"checklist": self.list["id"], "subject": "Block A",
                                         "about": {"kind": "sitelogs.site", "id": str(self.firm["id"])}})
        changed = self.call("inspections.checklist.set", {"id": self.list["id"], "items": ITEMS[:2]}, self.boss,
                            self.firm)
        self.assertEqual(changed["version"], 2)
        same = self.call("inspections.checklist.set", {"id": self.list["id"], "items": ITEMS[:2]}, self.boss,
                         self.firm)
        self.assertEqual(same["version"], 2)
        shown = self.do("inspection.show", {"id": x["id"]})
        self.assertEqual((shown["version"], len(shown["items"])), (1, 4))
        about = self.do("inspection.list", {"about": {"kind": "sitelogs.site", "id": str(self.firm["id"])}})
        self.assertEqual([i["id"] for i in about["items"]], [x["id"]])
        self.call("inspections.checklist.set", {"id": self.list["id"], "active": False}, self.boss, self.firm)
        with self.assertRaises(Conflict):
            self.do("inspection.start", {"checklist": self.list["id"], "subject": "Block C"})
        for bad in ([], [{"question": ""}], [{"key": "a", "question": "x"}, {"key": "a", "question": "y"}],
                    [{"question": "x", "weight": 500}]):
            with self.assertRaises(Invalid):
                self.call("inspections.checklist.set", {"name": "Bad", "items": bad}, self.boss, self.firm)

    def test_places_stay_apart(self):
        other, theirs = self.owner("Mjenzi")
        their_list = self.call("inspections.checklist.set", {"name": "Theirs", "items": ITEMS}, other, theirs)
        with self.assertRaises(NotFound):
            self.do("inspection.start", {"checklist": their_list["id"], "subject": "Sneak"})
        mine = self.do("inspection.start", {"checklist": self.list["id"], "subject": "Block B"})
        with self.assertRaises(NotFound):
            self.call("inspections.inspection.show", {"id": mine["id"]}, other, theirs)
        out = self.walk([{"key": "harness", "answer": "pass"}, {"key": "guardrails", "answer": "pass"},
                         {"key": "housekeeping", "answer": "fail", "note": "Rubble"},
                         {"key": "signage", "answer": "pass"}])
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid) as outsider:
            self.do("action.assign", {"id": out["actions"][0]["id"], "owner": str(stranger.id)})
        self.assertEqual(outsider.exception.fields, {"owner": "not_in_this_place"})

    def test_a_sites_summary_in_sitelogs_shows_its_inspections(self):
        site = self.call("sitelogs.site.set", {"name": "Mikocheni"}, self.boss, self.firm)
        about = {"kind": "sitelogs.site", "id": site["id"]}
        x = self.do("inspection.start", {"checklist": self.list["id"], "subject": "Scaffold", "about": about})
        self.do("inspection.answer", {"id": x["id"], "answers": [
            {"key": "harness", "answer": "pass"}, {"key": "guardrails", "answer": "pass"},
            {"key": "housekeeping", "answer": "fail", "note": "Rubble"}, {"key": "signage", "answer": "pass"}]})
        self.do("inspection.submit", {"id": x["id"]})
        self.do("inspection.start", {"checklist": self.list["id"], "subject": "Elsewhere"})
        out = self.call("sitelogs.log.list", {"site": site["id"]}, self.boss, self.firm)
        self.assertEqual(out["about"]["inspections"], {"inspections": 1, "submitted": 1, "passed": 1,
                                                       "critical_failed": 0, "average_score": 85.7,
                                                       "open_actions": 1})
