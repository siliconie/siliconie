from datetime import date, timedelta

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import RegistersTestCase


class Layers(LayerTests):
    package = "siliconie.registers"


class Attacks(AttackTests):
    packages = ["registers"]


TODAY = date.today()


class Base(RegistersTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.teacher, self.maths, self.mama = self.person("Mwalimu"), self.person("Maths"), self.person("Mama")
        for p in (self.teacher, self.maths):
            self.join(p, self.school)
        year = self.call("academics.period.create", {"name": "This year", "start_on": str(TODAY - timedelta(200)),
                                                     "end_on": str(TODAY + timedelta(100))}, self.head, self.school)
        prog = self.call("academics.programme.create", {"code": "OL", "name": "O-Level", "stages": 1,
                                                        "stage_label": "Form"}, self.head, self.school)
        self.subject = self.call("academics.subject.create", {"code": "MATH", "name": "Mathematics"}, self.head,
                                 self.school)
        self.call("academics.curriculum.set", {"programme": prog["id"], "stage": 1, "subject": self.subject["id"]},
                  self.head, self.school)
        self.klass = self.call("academics.class.create", {"period": year["id"], "programme": prog["id"], "stage": 1,
                                                          "label": "A", "teacher": str(self.teacher.id)}, self.head,
                               self.school)
        self.call("academics.teaching.assign", {"id": self.klass["subjects"][0]["id"], "teacher": str(self.maths.id)},
                  self.head, self.school)
        self.pupils = {}
        for name in ("Asha", "Juma", "Neema"):
            s = self.call("enrolment.student.create", {"name": name}, self.head, self.school)
            self.call("enrolment.enrol", {"id": s["id"], "programme": prog["id"], "period": year["id"],
                                          "class_id": self.klass["id"]}, self.head, self.school)
            self.pupils[name] = s["id"]
        self.call("enrolment.guardian.add", {"id": self.pupils["Asha"], "name": "Mama", "person": str(self.mama.id)},
                  self.head, self.school)

    def take(self, who, marks, **more):
        return self.call("registers.take", {"class_id": self.klass["id"], "marks": marks, **more}, who, self.school,
                         audience="member")


class Taking(Base):
    def test_a_teacher_takes_the_register_and_guardians_hear_of_absences(self):
        r = self.take(self.teacher, [{"student": self.pupils["Asha"], "status": "absent"},
                                     {"student": self.pupils["Juma"], "status": "late", "minutes_late": 10}])
        self.assertEqual([(m["name"], m["status"]) for m in r["marks"]],
                         [("Asha", "absent"), ("Juma", "late"), ("Neema", "present")])
        told = Notification.objects.get(recipient_id=self.mama.id)
        self.assertEqual(told.title, f"Asha was absent on {TODAY.isoformat()}")
        again = self.take(self.teacher, [{"student": self.pupils["Juma"], "status": "present"}])
        self.assertEqual(again["id"], r["id"])
        self.assertEqual([m["status"] for m in again["marks"]], ["absent", "present", "present"])
        self.assertEqual(Notification.objects.filter(recipient_id=self.mama.id).count(), 1)

        with self.assertRaises(Forbidden) as err:
            self.take(self.maths, [])
        self.assertEqual(err.exception.code, "not_your_register")
        lesson = self.take(self.maths, [], subject=self.subject["id"])
        self.assertEqual(lesson["subject_name"], "Mathematics")
        with self.assertRaises(Conflict) as err:
            self.take(self.teacher, [], day=str(TODAY - timedelta(days=8)))
        self.assertEqual(err.exception.code, "register_too_old")
        old = self.call("registers.register.take", {"class_id": self.klass["id"], "day": str(TODAY - timedelta(8)),
                                                    "marks": []}, self.head, self.school)
        self.assertEqual(len(old["marks"]), 3)
        with self.assertRaises(Invalid) as err:
            self.take(self.teacher, [], day=str(TODAY + timedelta(days=1)))
        self.assertEqual(err.exception.fields, {"day": "register_day_ahead"})
        with self.assertRaises(Invalid) as err:
            self.take(self.teacher, [{"student": self.pupils["Asha"], "status": "present", "minutes_late": 5}])
        self.assertEqual(err.exception.fields, {"marks": "invalid_minutes_late"})
        stranger = self.call("enrolment.student.create", {"name": "Elsewhere"}, self.head, self.school)
        with self.assertRaises(Invalid) as err:
            self.take(self.teacher, [{"student": stranger["id"], "status": "absent"}])
        self.assertEqual(err.exception.fields, {"marks": "not_in_this_class"})

        self.call("registers.mark.excuse", {"id": r["id"], "student": self.pupils["Asha"], "note": "Clinic"},
                  self.head, self.school)
        summary = self.call("registers.class.summary", {"class_id": self.klass["id"]}, self.head, self.school)
        asha = next(s for s in summary["students"] if s["name"] == "Asha")
        self.assertEqual((asha["excused"], asha["present"], asha["total"]), (1, 1, 2))
        self.assertEqual(str(asha["rate"]), "50.0")
        self.assertEqual(summary["registers"], 2)
        mine = self.call("registers.mine.summary", {"id": self.pupils["Asha"]}, self.mama, self.school,
                         audience="member")
        self.assertEqual([(x["status"], x["note"]) for x in mine["missed"]], [("excused", "Clinic")])
        with self.assertRaises(NotFound):
            self.call("registers.mine.summary", {"id": self.pupils["Juma"]}, self.mama, self.school,
                      audience="member")
        with self.assertRaises(Conflict):
            self.call("academics.class.remove", {"id": self.klass["id"]}, self.head, self.school)

    def test_guardians_are_not_told_when_the_place_says_so(self):
        self.call("kernel.settings.set", {"key": "registers.tell_guardians", "value": False}, self.head, self.school)
        self.take(self.teacher, [{"student": self.pupils["Asha"], "status": "absent"}])
        self.assertFalse(Notification.objects.filter(recipient_id=self.mama.id).exists())
