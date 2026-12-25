from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import LabsTestCase


class Layers(LayerTests):
    package = "siliconie.labs"


class Attacks(AttackTests):
    packages = ["labs"]


class Labs(LabsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Dr Ali", "clinician"), ("Juma", "lab_technician"),
                           ("Halima", "lab_technician")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.boss_do("test.set", {"code": "hb", "name": "Haemoglobin", "unit": "g/dL", "low": 12, "high": 16,
                                  "critical_low": 7})
        self.boss_do("test.set", {"code": "MRDT", "name": "Malaria rapid test", "kind": "text",
                                  "answers": ["Positive", "Negative"], "abnormal": ["positive"]})
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma"}, self.staff["Rehema"],
                               self.clinic)
        self.visit = self.call("visits.visit.start", {"patient": self.amina["id"]}, self.staff["Rehema"],
                               self.clinic)
        self.call("visits.visit.call", {"id": self.visit["id"]}, self.staff["Dr Ali"], self.clinic)

    def boss_do(self, op, data):
        return self.call(f"labs.{op}", data, self.boss, self.clinic)

    def do(self, op, data, who):
        return self.call(f"labs.{op}", data, self.staff[who], self.clinic)

    def order(self, tests=("HB", "MRDT"), **extra):
        return self.do("order.create", {"visit": self.visit["id"], "tests": list(tests), **extra}, "Dr Ali")

    def test_an_order_goes_from_sample_to_released_results_checked_by_someone_else(self):
        o = self.order()
        self.assertRegex(o["number"], r"^LAB-\d{4}-00001$")
        with self.assertRaises(Conflict) as early:
            self.do("order.results", {"id": o["id"], "results": {"HB": 10}}, "Juma")
        self.assertEqual(early.exception.code, "lab_order_not_collected")
        self.do("order.collect", {"id": o["id"], "sample_number": "S-0042"}, "Juma")
        with self.assertRaises(Invalid) as missing:
            self.do("order.results", {"id": o["id"], "results": {"HB": "10.5"}}, "Juma")
        self.assertEqual(missing.exception.fields, {"results": "every_test_needs_a_result"})
        r = self.do("order.results", {"id": o["id"], "results": {"hb": "10.5", "MRDT": {"value": "POSITIVE",
                                                                                       "comment": "P. falciparum"}}},
                    "Juma")
        self.assertEqual([(i["value"], i["flag"]) for i in r["items"]], [("10.5", "L"), ("positive", "A")])
        with self.assertRaises(Conflict) as own:
            self.do("order.release", {"id": o["id"]}, "Juma")
        self.assertEqual(own.exception.code, "check_someone_elses_results")
        done = self.do("order.release", {"id": o["id"]}, "Halima")
        self.assertEqual(done["status"], "released")
        self.assertTrue(Notification.objects.filter(recipient_id=self.staff["Dr Ali"].id,
                                                    title__startswith="Lab results ready").exists())
        with self.assertRaises(Conflict) as fixed:
            self.do("order.results", {"id": o["id"], "results": {"HB": 13, "MRDT": "negative"}}, "Juma")
        self.assertEqual(fixed.exception.code, "lab_order_released")

    def test_a_critical_result_is_marked_so(self):
        o = self.order(["HB"], urgent=True)
        self.do("order.collect", {"id": o["id"], "sample_number": "S-1"}, "Juma")
        r = self.do("order.results", {"id": o["id"], "results": {"HB": "6.1"}}, "Juma")
        self.assertTrue(r["items"][0]["critical"])
        self.do("order.release", {"id": o["id"]}, "Halima")
        self.assertTrue(Notification.objects.filter(recipient_id=self.staff["Dr Ali"].id,
                                                    title__startswith="CRITICAL").exists())

    def test_the_worklist_is_urgent_first_and_the_catalogue_is_checked(self):
        first = self.order(["HB"])
        second = self.order(["MRDT"], urgent=True)
        self.assertEqual([x["id"] for x in self.do("worklist", None, "Juma")["items"]], [second["id"], first["id"]])
        with self.assertRaises(Invalid) as unknown:
            self.order(["XYZ"])
        self.assertEqual(unknown.exception.fields, {"tests": "unknown_test"})
        with self.assertRaises(Conflict):
            self.boss_do("test.set", {"code": "HB", "name": "Again"})
        for given, field, code in [({"code": "CRP", "name": "C-reactive protein", "low": 10, "high": 5},
                                    "high", "range_upside_down"),
                                   ({"code": "HIV", "name": "HIV", "kind": "text"}, "answers", "give_the_answers"),
                                   ({"code": "U A", "name": "x"}, "code", "invalid_test_code")]:
            with self.assertRaises(Invalid) as bad:
                self.boss_do("test.set", given)
            self.assertEqual(bad.exception.fields, {field: code})
        with self.assertRaises(Forbidden):
            self.do("test.set", {"code": "ESR", "name": "ESR"}, "Juma")
        with self.assertRaises(Invalid) as words:
            self.do("order.collect", {"id": second["id"], "sample_number": "S-2"}, "Juma")
            self.do("order.results", {"id": second["id"], "results": {"MRDT": "maybe"}}, "Juma")
        self.assertEqual(words.exception.fields, {"results": "not_an_answer"})

    def test_a_linked_patient_sees_released_results_only(self):
        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)}, self.staff["Rehema"],
                  self.clinic)
        o = self.order(["HB"])
        self.do("order.collect", {"id": o["id"], "sample_number": "S-3"}, "Juma")
        self.do("order.results", {"id": o["id"], "results": {"HB": 13}}, "Juma")
        self.assertEqual(self.call("labs.mine.list", None, person, self.clinic, audience="member")["items"], [])
        self.do("order.release", {"id": o["id"]}, "Halima")
        mine = self.call("labs.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual((mine[0]["items"][0]["value"], mine[0]["items"][0]["flag"]), ("13.0", ""))
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("labs.order.show", {"id": o["id"]}, other, there)
