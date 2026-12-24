from datetime import date

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.academics.application import personal
from siliconie.academics.domain import rules
from siliconie.academics.interface import api as academics

from support import AcademicsTestCase


class Layers(LayerTests):
    package = "siliconie.academics"


class Attacks(AttackTests):
    packages = ["academics"]


class Rules(SimpleTestCase):
    def test_codes_and_names(self):
        self.assertEqual(rules.code(" math-1 "), "MATH-1")
        with self.assertRaises(ValueError):
            rules.code("two words")
        self.assertEqual(rules.class_name("Form", 1, "A"), "Form 1 A")
        self.assertEqual(rules.class_name("", 2, ""), "2")
        self.assertTrue(rules.overlaps(date(2027, 1, 1), date(2027, 3, 1), date(2027, 3, 1), date(2027, 6, 1)))


class Base(AcademicsTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.asha, self.juma, self.stranger = self.person("Asha"), self.person("Juma"), self.person("Stranger")
        self.join(self.asha, self.school)
        self.join(self.juma, self.school)

    def act(self, operation, data, by=None):
        return self.call(f"academics.{operation}", data, by or self.head, self.school)

    def me(self, operation, data, who):
        return self.call(f"academics.{operation}", data, who, self.school, audience="member")

    def year(self, name="2027", start=date(2027, 1, 4), end=date(2027, 12, 3)):
        return self.act("period.create", {"name": name, "start_on": str(start), "end_on": str(end)})

    def term(self, year, name, start, end):
        return self.act("period.create", {"kind": "term", "year": year["id"], "name": name, "start_on": str(start),
                                          "end_on": str(end)})

    def olevel(self):
        prog = self.act("programme.create", {"code": "o-level", "name": "O-Level", "stages": 4,
                                             "stage_label": "Form", "level": "secondary"})
        subjects = {c: self.act("subject.create", {"code": c, "name": n})["id"]
                    for c, n in (("MATH", "Mathematics"), ("ENG", "English"), ("BIO", "Biology"))}
        self.act("curriculum.set", {"programme": prog["id"], "stage": 1, "subject": subjects["MATH"]})
        self.act("curriculum.set", {"programme": prog["id"], "stage": 1, "subject": subjects["ENG"]})
        return prog, subjects


class Periods(Base):
    def test_a_year_holds_terms_that_never_overlap(self):
        y = self.year()
        self.assertEqual((y["kind"], y["status"]), ("year", "planned"))
        one = self.term(y, "Term 1", date(2027, 1, 4), date(2027, 6, 4))
        with self.assertRaises(Invalid) as err:
            self.term(y, "Term 2", date(2027, 6, 1), date(2027, 12, 3))
        self.assertEqual(err.exception.fields, {"start_on": "periods_overlap"})
        with self.assertRaises(Invalid) as err:
            self.term(y, "Term 2", date(2027, 7, 1), date(2028, 1, 10))
        self.assertEqual(err.exception.fields, {"start_on": "term_outside_year"})
        self.term(y, "Term 2", date(2027, 7, 5), date(2027, 12, 3))
        with self.assertRaises(Invalid):
            self.year("2027 again", date(2027, 11, 1), date(2028, 10, 1))
        with self.assertRaises(Invalid) as err:
            self.act("period.update", {"id": y["id"], "end_on": "2027-11-30"})
        self.assertEqual(err.exception.fields, {"start_on": "year_leaves_out_terms"})
        listed = self.act("period.list", {})["items"]
        self.assertEqual([t["name"] for t in listed[0]["terms"]], ["Term 1", "Term 2"])

        with self.assertRaises(Conflict) as err:
            self.act("period.open", {"id": one["id"]})
        self.assertEqual(err.exception.code, "year_not_open")
        self.act("period.open", {"id": y["id"]})
        self.act("period.open", {"id": one["id"]})
        self.assertEqual(academics.current(self.school_id, date(2027, 3, 1))["term"]["name"], "Term 1")
        self.assertIsNone(academics.current(self.school_id, date(2027, 8, 1))["term"])
        with self.assertRaises(Conflict) as err:
            self.act("period.close", {"id": y["id"]})
        self.assertEqual(err.exception.code, "terms_still_open")
        self.act("period.close", {"id": one["id"]})
        self.act("period.close", {"id": y["id"]})
        with self.assertRaises(Conflict):
            self.act("period.update", {"id": y["id"], "name": "Old"})
        with self.assertRaises(Conflict):
            self.act("period.remove", {"id": y["id"]})

    @property
    def school_id(self):
        return self.id_of(self.school)


class Classes(Base):
    def test_a_class_takes_its_stages_subjects_and_teachers_are_told(self):
        y = self.year()
        prog, subjects = self.olevel()
        shown = self.act("programme.show", {"id": prog["id"]})
        self.assertEqual(prog["code"], "O-LEVEL")
        self.assertEqual([s["code"] for s in shown["curriculum"][0]["subjects"]], ["MATH", "ENG"])
        self.assertEqual(shown["curriculum"][1]["name"], "Form 2")
        with self.assertRaises(Invalid) as err:
            self.act("subject.create", {"code": "MATH", "name": "Maths again"})
        self.assertEqual(err.exception.fields, {"code": "academic_code_taken"})

        with self.assertRaises(Invalid) as err:
            self.act("class.create", {"period": y["id"], "programme": prog["id"], "stage": 1, "label": "A",
                                      "teacher": str(self.stranger.id)})
        self.assertEqual(err.exception.fields, {"teacher": "teacher_not_a_member"})
        a = self.act("class.create", {"period": y["id"], "programme": prog["id"], "stage": 1, "label": "A",
                                      "teacher": str(self.asha.id), "capacity": 45})
        self.assertEqual(a["name"], "Form 1 A")
        self.assertEqual([s["code"] for s in a["subjects"]], ["MATH", "ENG"])
        with self.assertRaises(Invalid) as err:
            self.act("class.create", {"period": y["id"], "programme": prog["id"], "stage": 1, "label": "a"})
        self.assertEqual(err.exception.fields, {"label": "class_name_taken"})
        with self.assertRaises(Invalid) as err:
            self.act("class.create", {"period": y["id"], "programme": prog["id"], "stage": 5})
        self.assertEqual(err.exception.fields, {"stage": "out_of_range"})
        with self.assertRaises(Invalid) as err:
            self.act("programme.update", {"id": prog["id"], "stages": 0})
        with self.assertRaises(Invalid) as err:
            self.act("teaching.add", {"id": a["id"], "subject": subjects["BIO"]})
        self.assertEqual(err.exception.fields, {"subject": "subject_not_in_curriculum"})

        maths = next(s for s in a["subjects"] if s["code"] == "MATH")
        done = self.act("teaching.assign", {"id": maths["id"], "teacher": str(self.juma.id), "hours": 5})
        self.assertEqual(next(s for s in done["subjects"] if s["code"] == "MATH")["teacher_name"], "Juma")
        told = {n.recipient_id: n.title for n in Notification.objects.all()}
        self.assertEqual(told[self.asha.id], "You are the class teacher of Form 1 A")
        self.assertEqual(told[self.juma.id], "You teach Mathematics to Form 1 A")

        self.call("kernel.settings.set", {"key": "academics.keep_to_curriculum", "value": False}, self.head,
                  self.school)
        with_bio = self.act("teaching.add", {"id": a["id"], "subject": subjects["BIO"]})
        self.assertEqual(len(with_bio["subjects"]), 3)
        with self.assertRaises(Conflict) as err:
            self.act("subject.remove", {"id": subjects["BIO"]})
        self.assertEqual(err.exception.code, "subject_in_use")
        with self.assertRaises(Invalid) as err:
            self.act("programme.update", {"id": prog["id"], "stages": 0})
        self.assertEqual(err.exception.fields, {"stages": "out_of_range"})

        mine = self.me("mine", {}, self.juma)
        self.assertEqual([(t["class_name"], t["code"]) for t in mine["teaches"]], [("Form 1 A", "MATH")])
        self.assertEqual([c["name"] for c in self.me("mine", {}, self.asha)["class_teacher_of"]], ["Form 1 A"])
        self.assertEqual(self.me("mine.class", {"id": a["id"]}, self.juma)["name"], "Form 1 A")
        with self.assertRaises(Forbidden):
            self.me("mine.class", {"id": a["id"]}, self.stranger)
        self.assertTrue(academics.teaches(self.juma.id, a["id"], maths["subject"]))
        self.assertTrue(academics.teaches(self.juma.id, a["id"]))
        self.assertFalse(academics.teaches(self.juma.id, a["id"], subjects["ENG"]))
        self.assertTrue(academics.teaches(self.asha.id, a["id"]))

        with self.assertRaises(Conflict):
            self.act("programme.remove", {"id": prog["id"]})
        with self.assertRaises(NotFound):
            self.act("class.show", {"id": str(y["id"])})
        self.act("class.remove", {"id": a["id"]})
        self.assertEqual(self.act("class.list", {"period": y["id"]})["items"], [])

    def test_erasing_a_teacher_keeps_the_classes(self):
        y = self.year()
        prog, _ = self.olevel()
        a = self.act("class.create", {"period": y["id"], "programme": prog["id"], "stage": 1, "label": "A",
                                      "teacher": str(self.asha.id)})
        with system_context(self.id_of(self.school)) as ctx:
            self.assertEqual(personal.export(ctx, self.asha.id)["class_teacher_of"][0]["class"], "Form 1 A")
            self.assertEqual(personal.erase(ctx, self.asha.id), 1)
        self.assertIsNone(self.act("class.show", {"id": a["id"]})["teacher"])

    def test_other_places_classes_stay_out_of_reach(self):
        y = self.year()
        prog, _ = self.olevel()
        a = self.act("class.create", {"period": y["id"], "programme": prog["id"], "stage": 1})
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("academics.class.show", {"id": a["id"]}, other, there)
        with self.assertRaises(Forbidden):
            self.call("academics.class.list", {}, self.asha, self.school)
