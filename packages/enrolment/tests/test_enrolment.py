from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.enrolment.application import personal
from siliconie.enrolment.interface import api as enrolment

from support import EnrolmentTestCase


class Layers(LayerTests):
    package = "siliconie.enrolment"


class Attacks(AttackTests):
    packages = ["enrolment"]


class Base(EnrolmentTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.mama = self.person("Mama Asha")
        self.y1 = self.call("academics.period.create", {"name": "2027", "start_on": "2027-01-04",
                                                        "end_on": "2027-12-03"}, self.head, self.school)
        self.y2 = self.call("academics.period.create", {"name": "2028", "start_on": "2028-01-03",
                                                        "end_on": "2028-12-01"}, self.head, self.school)
        self.prog = self.call("academics.programme.create", {"code": "OL", "name": "O-Level", "stages": 2,
                                                             "stage_label": "Form"}, self.head, self.school)
        self.f1a = self.klass(self.y1, 1, "A", capacity=2)
        self.f1b = self.klass(self.y1, 1, "B")
        self.f2a = self.klass(self.y2, 2, "A")

    def klass(self, year, stage, label, **more):
        return self.call("academics.class.create", {"period": year["id"], "programme": self.prog["id"],
                                                    "stage": stage, "label": label, **more}, self.head, self.school)

    def act(self, operation, data, by=None):
        return self.call(f"enrolment.{operation}", data, by or self.head, self.school)

    def me(self, operation, data, who):
        return self.call(f"enrolment.{operation}", data, who, self.school, audience="member")

    def pupil(self, name, **more):
        s = self.act("student.create", {"name": name, **more})
        self.act("enrol", {"id": s["id"], "programme": self.prog["id"], "period": self.y1["id"], "stage": 1})
        return s


class Students(Base):
    def test_students_are_numbered_enrolled_placed_and_moved_up(self):
        asha = self.pupil("Asha")
        juma = self.pupil("Juma")
        neema = self.pupil("Neema", number="tz-2027/9")
        self.assertEqual((asha["number"], neema["number"]), ("S00001", "TZ-2027/9"))
        with self.assertRaises(Invalid) as err:
            self.act("student.create", {"name": "Again", "number": "S00001"})
        self.assertEqual(err.exception.fields, {"number": "student_number_taken"})
        with self.assertRaises(Conflict) as err:
            self.act("enrol", {"id": asha["id"], "programme": self.prog["id"], "period": self.y1["id"]})
        self.assertEqual(err.exception.code, "already_in_programme")
        with self.assertRaises(Invalid) as err:
            self.act("place", {"id": asha["id"], "class_id": self.f2a["id"]})
        self.assertEqual(err.exception.fields, {"class": "class_of_another_stage"})

        self.act("place", {"id": asha["id"], "class_id": self.f1a["id"]})
        self.act("place", {"id": juma["id"], "class_id": self.f1a["id"]})
        with self.assertRaises(Conflict) as err:
            self.act("place", {"id": neema["id"], "class_id": self.f1a["id"]})
        self.assertEqual(err.exception.code, "class_full")
        self.act("place", {"id": neema["id"], "class_id": self.f1b["id"]})
        self.act("place", {"id": juma["id"], "class_id": self.f1b["id"]})
        self.assertEqual([s["name"] for s in self.act("class.roster", {"id": self.f1b["id"]})["items"]],
                         ["Juma", "Neema"])
        shown = self.act("student.show", {"id": juma["id"]})
        self.assertEqual([(c["class_name"], c["status"]) for c in shown["classes"]],
                         [("Form 1 A", "moved"), ("Form 1 B", "sitting")])
        self.assertEqual(self.act("student.list", {"class_id": self.f1b["id"], "q": "nee"})["items"][0]["class_name"],
                         "Form 1 B")
        with self.assertRaises(Conflict):
            self.call("academics.class.remove", {"id": self.f1b["id"]}, self.head, self.school)

        done = self.act("promote", {"from_class": self.f1b["id"], "to_class": self.f2a["id"],
                                    "leave": [neema["id"]]})
        self.assertEqual(done, {"moved": 1, "graduated": 0, "kept": 1})
        self.assertEqual(self.act("student.show", {"id": juma["id"]})["enrolments"][0]["stage_name"], "Form 2")
        self.assertTrue(enrolment.sits_in(juma["id"], self.f2a["id"]))
        self.assertEqual(self.act("promote", {"from_class": self.f2a["id"]}),
                         {"moved": 0, "graduated": 1, "kept": 0})
        left = self.act("student.show", {"id": juma["id"]})
        self.assertEqual((left["active"], left["enrolments"][0]["status"], left["classes"][-1]["status"]),
                         (False, "graduated", "left"))
        with self.assertRaises(Invalid) as err:
            self.act("promote", {"from_class": self.f1a["id"]})
        self.assertEqual(err.exception.fields, {"to_class": "required"})

    def test_guardians_with_accounts_see_their_child_and_are_told(self):
        asha = self.pupil("Asha")
        with self.assertRaises(Invalid) as err:
            self.act("guardian.add", {"id": asha["id"], "name": "Mama"})
        self.assertEqual(err.exception.fields, {"phone": "guardian_needs_a_way_to_reach"})
        self.act("guardian.add", {"id": asha["id"], "name": "Mama Asha", "relation": "mother",
                                  "person": str(self.mama.id)})
        dad = self.act("guardian.add", {"id": asha["id"], "name": "Baba", "phone": "0712345678", "primary": True})
        self.assertEqual([g["name"] for g in dad["guardians"]], ["Baba", "Mama Asha"])
        self.act("place", {"id": asha["id"], "class_id": self.f1a["id"]})
        self.assertEqual(Notification.objects.get(recipient_id=self.mama.id).title, "Asha is in Form 1 A")
        mine = self.me("mine", {}, self.mama)["items"]
        self.assertEqual([(s["name"], s["as"], s["class_name"]) for s in mine], [("Asha", "mother", "Form 1 A")])
        self.assertNotIn("notes", self.me("mine.show", {"id": asha["id"]}, self.mama))
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.me("mine.show", {"id": asha["id"]}, stranger)
        with self.assertRaises(Forbidden):
            self.call("enrolment.student.list", {}, self.mama, self.school)
        with system_context(self.id_of(self.school)) as ctx:
            self.assertEqual(personal.erase(ctx, self.mama.id), 1)
        self.assertEqual(self.me("mine", {}, self.mama)["items"], [])

    def test_an_admitted_applicant_becomes_a_student(self):
        intake = self.call("admissions.intake.create", {"programme": self.prog["id"], "period": self.y1["id"]},
                           self.head, self.school)
        self.call("admissions.intake.open", {"id": intake["id"]}, self.head, self.school)
        a = self.call("admissions.application.send", {"intake": intake["id"], "name": "Baraka",
                                                      "guardian_name": "Mama Baraka", "guardian_relation": "mother",
                                                      "guardian_phone": "0755000111"}, self.mama, self.school,
                      audience="member")
        for step, data in (("offer", {}), ("answer", {"accept": True}), ("admit", {})):
            self.call(f"admissions.application.{step}", {"id": a["id"], **data}, self.head, self.school)
        found = self.act("student.list", {"q": "baraka"})["items"]
        self.assertEqual(len(found), 1)
        shown = self.act("student.show", {"id": found[0]["id"]})
        self.assertEqual([(g["name"], g["has_account"]) for g in shown["guardians"]], [("Mama Baraka", True)])
        self.assertEqual(shown["enrolments"][0]["stage_name"], "Form 1")
        self.assertEqual([s["name"] for s in self.me("mine", {}, self.mama)["items"]], ["Baraka"])
