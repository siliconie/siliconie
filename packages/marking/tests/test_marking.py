from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, registry
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.marking.infrastructure.models import Script
from siliconie.marking.interface.readers import Reader

from support import MarkingTestCase


class Layers(LayerTests):
    package = "siliconie.marking"


class Attacks(AttackTests):
    packages = ["marking"]


class FakeReader(Reader):
    key = "fake.ocr"
    label = "Fake OCR"

    def read(self, ctx, exam, file):
        return {"exam_number": "S0102/0007", "exam_number_confidence": 0.98, "total": "17",
                "total_confidence": 0.95,
                "marks": [{"no": "1", "mark": "8", "confidence": 0.99}, {"no": "2(b)", "mark": "7", "confidence": 0.6},
                          {"no": "3", "mark": "12", "confidence": 0.97}]}


class Marking(MarkingTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.school = self.owner("Azania")
        self.teacher, self.other_teacher = self.person("Mwalimu Asha"), self.person("Mwalimu Juma")
        for p in (self.teacher, self.other_teacher):
            self.join(p, self.school)
            self.grant(p, "examiner", self.school)
        self.exam = self.do("exam.set", {"title": "Form 2 Biology, Term 1", "subject": "Biology",
                                         "questions": [{"no": "1", "most": 10}, {"no": "2(b)", "most": 10},
                                                       {"no": "3", "most": 5}]})
        self.do("candidate.add", {"exam": self.exam["id"], "candidates": [
            {"exam_number": "S0102/0007", "name": "Neema"}, {"exam_number": "S0102/0008", "name": "Baraka"}]})

    def do(self, op, data, by=None):
        return self.call(f"marking.{op}", data, by or self.teacher, self.school)

    def test_a_read_script_is_reviewed_then_final(self):
        with registry.use("marking.reader", FakeReader()):
            self.assertEqual([x["key"] for x in self.do("readers", {})["items"]], ["fake.ocr"])
            s = self.do("script.add", {"exam": self.exam["id"], "reader": "fake.ocr", "file": "scan-1"})
        doubts = sorted((r["field"], r["reason"]) for r in s["open"])
        # 2(b) wasn't sure enough; 3 is over its most; 8 + 7 + 12 isn't the 17 written on it
        self.assertEqual(doubts, [("question:2(b)", "low_confidence"), ("question:3", "invalid"),
                                  ("total", "invalid")])
        self.assertEqual(s["status"], "pending")
        with self.assertRaises(Conflict):
            self.do("script.finalise", {"id": s["id"]})
        self.assertEqual(len(self.do("review", {"id": self.exam["id"]})["items"]), 3)
        with self.assertRaises(Invalid):
            self.do("script.correct", {"id": s["id"], "field": "question:3", "value": "6"})
        self.do("script.correct", {"id": s["id"], "field": "question:3", "value": "2"})
        s = self.do("script.correct", {"id": s["id"], "field": "question:2(b)", "value": "7"})
        self.assertEqual([r["field"] for r in s["open"]], [])  # 8 + 7 + 2 is 17 now
        self.assertEqual(self.do("script.finalise", {"id": s["id"]})["status"], "final")
        with self.assertRaises(Conflict):
            self.do("script.correct", {"id": s["id"], "field": "question:1", "value": "9"})
        r = self.do("results", {"id": self.exam["id"]})
        self.assertEqual((r["out_of"], r["rows"][0]["name"], r["rows"][0]["total"], r["rows"][0]["percent"],
                          r["missing"]), ("25", "Neema", "17", "68.0", ["S0102/0008"]))
        self.assertEqual(r["question_means"]["2(b)"], "7.00")

    def test_by_hand_unknown_numbers_and_the_bin(self):
        s = self.do("script.add", {"exam": self.exam["id"], "exam_number": "S0102/9999",
                                   "marks": [{"no": "1", "mark": 5}, {"no": "2(b)", "mark": 5}, {"no": "3", "mark": 5}]})
        self.assertEqual([(r["field"], r["reason"]) for r in s["open"]], [("exam_number", "invalid")])
        with self.assertRaises(Invalid):
            self.do("script.correct", {"id": s["id"], "field": "exam_number", "value": "S0102/1234"})
        s = self.do("script.correct", {"id": s["id"], "field": "exam_number", "value": "S0102/0008"})
        self.assertEqual(s["status"], "reviewed")
        twin = self.do("script.add", {"exam": self.exam["id"], "exam_number": "S0102/0008",
                                      "marks": [{"no": "1", "mark": 1}]})
        self.assertIn(("exam_number", "invalid"), [(r["field"], r["reason"]) for r in twin["open"]])
        self.assertIn(("question:3", "invalid"), [(r["field"], r["reason"]) for r in twin["open"]])  # no mark

        self.do("remove", {"kind": "script", "id": twin["id"]})
        self.assertEqual([x["id"] for x in self.do("script.list", {"exam": self.exam["id"], "removed": True})["items"]],
                         [twin["id"]])
        self.do("restore", {"kind": "script", "id": twin["id"]})
        self.do("remove", {"kind": "script", "id": twin["id"]})
        Script.objects.filter(id=twin["id"]).update(removed_at=timezone.now() - timedelta(days=8))
        Job.objects.filter(operation="marking.purge").update(run_at=timezone.now())
        self.settle()
        self.assertFalse(Script.objects.filter(id=twin["id"]).exists())

    def test_an_exam_is_its_examiners_own(self):
        with self.assertRaises(NotFound):
            self.do("exam.show", {"id": self.exam["id"]}, self.other_teacher)
        with self.assertRaises(NotFound):  # the owner doesn't see it either
            self.do("results", {"id": self.exam["id"]}, self.boss)
        self.do("script.add", {"exam": self.exam["id"], "exam_number": "S0102/0007",
                               "marks": [{"no": "1", "mark": 5}, {"no": "2(b)", "mark": 5}, {"no": "3", "mark": 5}]})
        seen = self.do("activity", {}, self.boss)["items"]
        self.assertEqual([(x["examiner"], x["scripts"], x["final"]) for x in seen], [(str(self.teacher.id), 1, 0)])
        self.assertNotIn("marks", seen[0])
        with self.assertRaises(Invalid):
            self.do("exam.set", {"title": "Bad", "questions": [{"no": "1", "most": 5}, {"no": "1", "most": 5}]})
        with self.assertRaises(Invalid):
            self.do("candidate.add", {"exam": self.exam["id"], "candidates": [{"exam_number": "S0102/0007"}]})
