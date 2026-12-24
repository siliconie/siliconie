from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.gradebook.domain import rules

from support import GradebookTestCase


class Layers(LayerTests):
    package = "siliconie.gradebook"


class Attacks(AttackTests):
    packages = ["gradebook"]


SCALE = [{"from": 75, "grade": "A", "points": 1, "remark": "Excellent"}, {"from": 60, "grade": "B", "points": 2},
         {"from": 45, "grade": "C", "points": 3}, {"from": 0, "grade": "F", "points": 5, "remark": "Fail"}]


class Base(GradebookTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.maths, self.mama = self.person("Mr Maths"), self.person("Mama Asha")
        self.join(self.maths, self.school)
        year = self.call("academics.period.create", {"name": "2027", "start_on": "2027-01-04",
                                                     "end_on": "2027-12-03"}, self.head, self.school)
        prog = self.call("academics.programme.create", {"code": "OL", "name": "O-Level", "stages": 1},
                         self.head, self.school)
        self.subjects = {}
        for code, name in (("MATH", "Mathematics"), ("ENG", "English")):
            s = self.call("academics.subject.create", {"code": code, "name": name}, self.head, self.school)
            self.call("academics.curriculum.set", {"programme": prog["id"], "stage": 1, "subject": s["id"]},
                      self.head, self.school)
            self.subjects[code] = s["id"]
        self.klass = self.call("academics.class.create", {"period": year["id"], "programme": prog["id"],
                                                          "stage": 1, "label": "A"}, self.head, self.school)
        maths = next(t for t in self.klass["subjects"] if t["subject"] == self.subjects["MATH"])
        self.call("academics.teaching.assign", {"id": maths["id"], "teacher": str(self.maths.id)}, self.head,
                  self.school)
        self.pupils = {}
        for name in ("Asha", "Juma", "Neema"):
            s = self.call("enrolment.student.create", {"name": name}, self.head, self.school)
            self.call("enrolment.enrol", {"id": s["id"], "programme": prog["id"], "period": year["id"],
                                          "class_id": self.klass["id"]}, self.head, self.school)
            self.pupils[name] = s["id"]
        self.call("enrolment.guardian.add", {"id": self.pupils["Asha"], "name": "Mama", "person": str(self.mama.id)},
                  self.head, self.school)
        self.call("gradebook.scale.set", {"name": "NECTA", "bands": SCALE}, self.head, self.school)

    def teach(self, op, data):
        return self.call(f"gradebook.teach.{op}", data, self.maths, self.school, audience="member")

    def assess(self, subject, name, marks, out_of=100, weight=1):
        a = self.call("gradebook.assessment.create", {"class_id": self.klass["id"], "subject": self.subjects[subject],
                                                      "name": name, "out_of": out_of, "weight": weight},
                      self.head, self.school)
        self.call("gradebook.assessment.mark", {"id": a["id"], "marks": [
            {"student": self.pupils[k], "marks": v} for k, v in marks.items()]}, self.head, self.school)
        self.call("gradebook.assessment.publish", {"id": a["id"]}, self.head, self.school)
        return a


class Rules(GradebookTestCase):
    def test_scales_and_places(self):
        with self.assertRaises(Exception):
            rules.bands([{"from": 50, "grade": "A"}, {"from": 60, "grade": "B"}])
        with self.assertRaises(Exception):
            rules.bands([{"from": 50, "grade": "A"}, {"from": 10, "grade": "B"}])
        self.assertEqual(rules.ranked({"a": 70, "b": 80, "c": 70, "d": 50, "e": None}),
                         {"a": 2, "b": 1, "c": 2, "d": 4, "e": None})


class Marking(Base):
    def test_a_teacher_sets_and_marks_and_guardians_see_it_once_out(self):
        with self.assertRaises(Forbidden) as err:
            self.teach("create", {"class_id": self.klass["id"], "subject": self.subjects["ENG"], "name": "Essay"})
        self.assertEqual(err.exception.code, "not_your_subject")
        a = self.teach("create", {"class_id": self.klass["id"], "subject": self.subjects["MATH"], "name": "Test 1",
                                  "out_of": 50})
        with self.assertRaises(Invalid) as err:
            self.teach("mark", {"id": a["id"], "marks": [{"student": self.pupils["Asha"], "marks": 51}]})
        self.assertEqual(err.exception.fields, {"marks": "out_of_range"})
        shown = self.teach("mark", {"id": a["id"], "marks": [
            {"student": self.pupils["Asha"], "marks": 40, "comment": "Good"},
            {"student": self.pupils["Juma"], "absent": True}]})
        self.assertEqual([(m["name"], str(m["marks"]) if m["marks"] is not None else None, m["absent"])
                          for m in shown["marks"]], [("Asha", "40.00", False), ("Juma", None, True),
                                                     ("Neema", None, False)])
        with self.assertRaises(NotFound):
            self.call("gradebook.mine.report_card", {"student": self.pupils["Juma"], "class_id": self.klass["id"]},
                      self.mama, self.school, audience="member")
        card = self.call("gradebook.mine.report_card", {"student": self.pupils["Asha"], "class_id": self.klass["id"]},
                         self.mama, self.school, audience="member")
        self.assertEqual(card["assessments"], [])
        self.teach("publish", {"id": a["id"]})
        told = Notification.objects.get(recipient_id=self.mama.id)
        self.assertEqual(told.title, "Marks for Test 1 in Mathematics are out")
        card = self.call("gradebook.mine.report_card", {"student": self.pupils["Asha"], "class_id": self.klass["id"]},
                         self.mama, self.school, audience="member")
        self.assertEqual([(x["name"], str(x["marks"]), x["comment"]) for x in card["assessments"]],
                         [("Test 1", "40.00", "Good")])
        maths = next(s for s in card["subjects"] if s["code"] == "MATH")
        self.assertEqual((str(maths["percent"]), maths["grade"], maths["remark"]), ("80.0", "A", "Excellent"))
        with self.assertRaises(Conflict) as err:
            self.teach("mark", {"id": a["id"], "marks": [{"student": self.pupils["Asha"], "marks": 45}]})
        self.assertEqual(err.exception.code, "assessment_published")
        with self.assertRaises(Conflict) as err:
            self.call("gradebook.assessment.remove", {"id": a["id"]}, self.head, self.school)
        self.assertEqual(err.exception.code, "assessment_published")
        with self.assertRaises(Conflict):
            self.call("academics.subject.remove", {"id": self.subjects["MATH"]}, self.head, self.school)

    def test_results_weigh_assessments_and_place_students(self):
        self.assess("MATH", "Test", {"Asha": 60, "Juma": 90, "Neema": 30})
        self.assess("MATH", "Exam", {"Asha": 80, "Juma": 70, "Neema": 40}, weight=3)
        self.assess("ENG", "Exam", {"Asha": 70, "Juma": 50, "Neema": 50})
        whole = self.call("gradebook.class.results", {"class_id": self.klass["id"]}, self.head, self.school)
        rows = {r["name"]: r for r in whole["students"]}
        maths = lambda name: next(s for s in rows[name]["subjects"] if s["code"] == "MATH")
        self.assertEqual(str(maths("Asha")["percent"]), "75.0")
        self.assertEqual(str(maths("Juma")["percent"]), "75.0")
        self.assertEqual((maths("Asha")["place"], maths("Juma")["place"], maths("Neema")["place"]), (1, 1, 3))
        self.assertEqual([(r["name"], str(r["average"]), r["place"], r["average_grade"]) for r in whole["students"]],
                         [("Asha", "72.5", 1, "B"), ("Juma", "62.5", 2, "B"), ("Neema", "43.8", 3, "F")])
        self.assertEqual(str(rows["Asha"]["points"]), "3.00")
        self.assertEqual([(s["code"], str(s["mean"])) for s in whole["subjects"]], [("ENG", "56.7"), ("MATH", "62.5")]
                         if whole["subjects"][0]["code"] == "ENG" else [("MATH", "62.5"), ("ENG", "56.7")])
        card = self.call("gradebook.report_card", {"class_id": self.klass["id"], "student": self.pupils["Neema"]},
                         self.head, self.school)
        self.assertEqual((card["place"], card["out_of"], len(card["assessments"])), (3, 3, 3))
