from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import IncidentsTestCase


class Layers(LayerTests):
    package = "siliconie.incidents"


class Attacks(AttackTests):
    packages = ["incidents"]


class Handling(IncidentsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.firm = self.owner("Jenga")
        self.officer = self.person("Salma")
        self.join(self.officer, self.firm)
        self.grant(self.officer, "safety_officer", self.firm)
        self.worker = self.person("Kombo")
        self.join(self.worker, self.firm)
        self.today = timezone.localdate(timezone=ZoneInfo("Africa/Dar_es_Salaam"))

    def do(self, op, data):
        return self.call(f"incidents.{op}", data, self.officer, self.firm)

    def report(self, **parts):
        data = {"kind": "near_miss", "location": "Block B, level 3", "description": "A plank fell"} | parts
        return self.call("incidents.mine.report", data, self.worker, self.firm, audience="member")

    def test_a_near_miss_reported_followed_up_and_closed(self):
        r = self.report()
        self.assertTrue(r["number"].startswith("INC-"))
        self.assertNotIn("findings", r)  # the reporter doesn't see the investigation
        full = self.do("incident.show", {"id": r["id"]})
        self.assertEqual((full["status"], full["reportable"], full["reported_by"]),
                         ("reported", False, str(self.worker.id)))
        self.do("incident.investigate", {"id": r["id"], "lead": str(self.officer.id),
                                         "findings": "Toe boards missing", "root_cause": "equipment"})
        with_action = self.do("action.add", {"id": r["id"], "title": "Fit toe boards on level 3",
                                             "owner": str(self.worker.id),
                                             "due_on": (self.today + timedelta(days=1)).isoformat()})
        act = with_action["actions"][0]
        self.assertTrue(Notification.objects.filter(recipient_id=self.worker.id,
                                                    title__startswith="Action for you").exists())
        with self.assertRaises(Conflict) as early:
            self.do("incident.close", {"id": r["id"]})
        self.assertEqual(early.exception.code, "incident_actions_open")
        mine = self.call("incidents.mine.actions", None, self.worker, self.firm, audience="member")["items"]
        self.assertEqual([a["id"] for a in mine], [act["id"]])
        self.call("incidents.mine.done", {"id": r["id"], "action": act["id"], "note": "Fitted"}, self.worker,
                  self.firm, audience="member")
        closed = self.do("incident.close", {"id": r["id"]})
        self.assertEqual(closed["status"], "closed")
        self.assertTrue(Notification.objects.filter(recipient_id=self.worker.id,
                                                    title__startswith="The incident you reported").exists())
        with self.assertRaises(Conflict):
            self.do("incident.change", {"id": r["id"], "severity": "major"})
        listed = self.call("incidents.mine.list", None, self.worker, self.firm, audience="member")["items"]
        self.assertEqual([x["status"] for x in listed], ["closed"])

    def test_what_must_be_reported_to_the_authorities(self):
        minor = self.report(kind="injury", people=[{"name": "Kombo", "role": "injured", "injury": "Cut finger",
                                                    "treatment": "first_aid", "days_lost": 0}])
        self.assertFalse(self.do("incident.show", {"id": minor["id"]})["reportable"])
        off = self.report(kind="injury", people=[{"name": "Ali", "role": "injured", "injury": "Sprained ankle",
                                                  "treatment": "clinic", "days_lost": 5}])
        shown = self.do("incident.show", {"id": off["id"]})
        self.assertEqual((shown["reportable"], shown["days_lost"]), (True, 5))
        self.do("incident.investigate", {"id": off["id"], "findings": "Uneven ground", "root_cause": "environment"})
        with self.assertRaises(Conflict) as not_yet:
            self.do("incident.close", {"id": off["id"]})
        self.assertEqual(not_yet.exception.code, "incident_not_reported")
        self.do("incident.reported", {"id": off["id"], "authority": "OSHA", "reference": "OSHA/2026/114"})
        self.assertEqual(self.do("incident.close", {"id": off["id"]})["status"], "closed")
        serious = self.report(kind="property_damage", severity="serious")
        with self.assertRaises(Conflict) as bare:
            self.do("incident.close", {"id": serious["id"]})
        self.assertEqual(bare.exception.code, "incident_not_investigated")
        down = self.do("incident.change", {"id": serious["id"], "severity": "minor"})
        self.assertTrue(down["reportable"])  # once it must be reported, it stays so
        self.call("incidents.incident.change", {"id": minor["id"], "people": [
            {"name": "Kombo", "role": "injured", "treatment": "hospital", "days_lost": 0}]}, self.boss, self.firm)
        self.assertTrue(self.do("incident.show", {"id": minor["id"]})["reportable"])

    def test_figures_for_a_period(self):
        self.report()
        self.report(kind="injury", people=[{"name": "Ali", "role": "injured", "treatment": "clinic",
                                            "days_lost": 4}, {"name": "Juma", "role": "witness"}])
        self.report(kind="injury", severity="moderate", people=[{"name": "Bakari", "role": "injured",
                                                                  "treatment": "first_aid", "days_lost": 1}],
                    happened_at=(timezone.now() - timedelta(hours=1)).isoformat())
        f = self.do("figures", {"first": (self.today - timedelta(days=7)).isoformat(), "hours": 250000})
        self.assertEqual((f["incidents"], f["near_misses"], f["lost_time_incidents"], f["days_lost"]), (3, 1, 2, 5))
        self.assertEqual(f["by_kind"], {"injury": 2, "near_miss": 1})
        self.assertEqual(f["by_severity"], {"minor": 2, "moderate": 1})
        self.assertEqual((f["reportable"], f["not_yet_reported"], f["ltifr"]), (1, 1, 8.0))
        with self.assertRaises(Invalid) as no:
            self.do("figures", {"hours": 0})
        self.assertEqual(no.exception.fields, {"hours": "invalid_hours_worked"})

    def test_what_a_report_refuses(self):
        for bad, field in (({"kind": "alien"}, "kind"), ({"severity": "extreme"}, "severity"),
                           ({"happened_at": (timezone.now() + timedelta(days=1)).isoformat()}, "happened_at"),
                           ({"people": [{"name": "X", "role": "boss"}]}, "people"),
                           ({"people": [{"name": "X", "days_lost": -1}]}, "people"),
                           ({"description": ""}, "description")):
            with self.assertRaises(Invalid) as no:
                self.report(**bad)
            self.assertIn(field, no.exception.fields)
        outsider = self.person("Passerby")
        with self.assertRaises(Forbidden) as stranger:
            self.call("incidents.mine.report", {"kind": "near_miss", "location": "Gate", "description": "x"},
                      outsider, self.firm, audience="member")
        self.assertEqual(stranger.exception.code, "not_your_place")
        with self.assertRaises(Forbidden):
            self.call("incidents.incident.show", {"id": self.report()["id"]}, self.worker, self.firm)

    def test_places_and_actions_stay_apart(self):
        other, theirs = self.owner("Mjenzi")
        r = self.report()
        with self.assertRaises(NotFound):
            self.call("incidents.incident.show", {"id": r["id"]}, other, theirs)
        added = self.do("action.add", {"id": r["id"], "title": "Check planks", "owner": str(self.officer.id)})
        with self.assertRaises(NotFound):  # not their action
            self.call("incidents.mine.done", {"id": r["id"], "action": added["actions"][0]["id"], "note": "x"},
                      self.worker, self.firm, audience="member")
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid) as outsider:
            self.do("action.add", {"id": r["id"], "title": "x", "owner": str(stranger.id)})
        self.assertEqual(outsider.exception.fields, {"owner": "not_in_this_place"})
        with self.assertRaises(Invalid):
            self.do("action.add", {"id": r["id"], "title": "x", "owner": str(self.worker.id),
                                   "due_on": (self.today - timedelta(days=1)).isoformat()})
