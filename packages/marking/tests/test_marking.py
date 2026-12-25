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


class ToTheGradebook(MarkingTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.bio = self.person("Mwalimu Asha")
        self.join(self.bio, self.school)
        self.grant(self.bio, "examiner", self.school)
        year = self.call("academics.period.create", {"name": "2027", "start_on": "2027-01-04",
                                                     "end_on": "2027-12-03"}, self.head, self.school)
        prog = self.call("academics.programme.create", {"code": "OL", "name": "O-Level", "stages": 1},
                         self.head, self.school)
        subject = self.call("academics.subject.create", {"code": "BIO", "name": "Biology"}, self.head, self.school)
        self.call("academics.curriculum.set", {"programme": prog["id"], "stage": 1, "subject": subject["id"]},
                  self.head, self.school)
        klass = self.call("academics.class.create", {"period": year["id"], "programme": prog["id"], "stage": 1,
                                                     "label": "A"}, self.head, self.school)
        teaching = next(t for t in klass["subjects"] if t["subject"] == subject["id"])
        self.call("academics.teaching.assign", {"id": teaching["id"], "teacher": str(self.bio.id)}, self.head,
                  self.school)
        self.students = {}
        for name in ("Neema", "Baraka"):
            s = self.call("enrolment.student.create", {"name": name}, self.head, self.school)
            self.call("enrolment.enrol", {"id": s["id"], "programme": prog["id"], "period": year["id"],
                                          "class_id": klass["id"]}, self.head, self.school)
            self.students[name] = s
        self.assessment = self.call("gradebook.assessment.create", {
            "class_id": klass["id"], "subject": subject["id"], "name": "Term 1 exam", "out_of": 100},
            self.head, self.school)

    def do(self, op, data):
        return self.call(f"marking.{op}", data, self.bio, self.school)

    def test_final_marks_go_to_the_gradebook_scaled(self):
        exam = self.do("exam.set", {"title": "Biology", "questions": [{"no": "1", "most": 20}, {"no": "2", "most": 30}]})
        self.do("candidate.add", {"exam": exam["id"], "candidates": [
            {"exam_number": "S0102/0007", "reg_number": self.students["Neema"]["number"], "name": "Neema"},
            {"exam_number": "S0102/0008", "reg_number": "NOT-HERE", "name": "Somebody"}]})
        for number, marks in (("S0102/0007", (15, 25)), ("S0102/0008", (10, 10))):
            s = self.do("script.add", {"exam": exam["id"], "exam_number": number,
                                       "marks": [{"no": "1", "mark": marks[0]}, {"no": "2", "mark": marks[1]}]})
            self.do("script.finalise", {"id": s["id"]})
        out = self.do("send", {"exam": exam["id"], "target": self.assessment["id"]})
        self.assertEqual((out["sent"], out["unmatched"], out["to"]), (1, ["S0102/0008"], "Term 1 exam"))
        got = self.call("gradebook.assessment.show", {"id": self.assessment["id"]}, self.head, self.school)
        neema = next(x for x in got["marks"] if x["student"] == self.students["Neema"]["id"])
        self.assertEqual(neema["marks"], "80.00")  # 40 of 50 is 80 of 100
        self.call("gradebook.assessment.publish", {"id": self.assessment["id"]}, self.head, self.school)
        with self.assertRaises(Conflict):  # published: teachers can't change it now
            self.do("send", {"exam": exam["id"], "target": self.assessment["id"]})
        with self.assertRaises(Invalid):
            self.do("send", {"exam": exam["id"], "target": exam["id"]})


import hashlib as _hashlib
import io as _io
import json as _json
from contextlib import ExitStack as _ExitStack

from siliconie.ai.interface.api import Answer as _Answer, Provider as _AIProvider
from siliconie.kernel import plugin as _plugin, registry as _registry
from siliconie.kernel.isolation import system_context as _system_context
from siliconie.storage.application.ports import Provider as _StorageProvider, Stored as _Stored
from siliconie.storage.interface import api as _storage

_SCAN = b"\x89PNG\r\n\x1a\n" + b"x" * 200


@_plugin("memory")
class _Shelf(_StorageProvider):
    label = "Memory"

    def __init__(self):
        self.kept = {}

    def ready(self, ctx):
        return True

    def put(self, ctx, key, stream, content_type, max_bytes):
        body = stream.read(max_bytes + 1)
        self.kept[key] = body
        return _Stored(len(body), _hashlib.sha256(body).hexdigest())

    def open(self, ctx, key):
        return _io.BytesIO(self.kept[key])

    def size(self, ctx, key):
        return len(self.kept.get(key, b""))

    def delete(self, ctx, key):
        self.kept.pop(key, None)


@_plugin("eyes")
class _Eyes(_AIProvider):
    label = "Eyes"

    def __init__(self):
        self.asked, self.reply = [], ""

    def answer(self, ctx, ask):
        self.asked.append(ask)
        return _Answer(self.reply, model="eyes-1")


class ReadByAI(MarkingTestCase):
    def setUp(self):
        super().setUp()
        self.eyes = _Eyes()
        stack = _ExitStack()
        stack.enter_context(_registry.use("storage.provider", _Shelf()))
        stack.enter_context(_registry.use("ai.provider", self.eyes))
        self.addCleanup(stack.close)
        self.head, self.school = self.owner("Head")
        self.call("kernel.settings.set", {"key": "ai.enabled", "value": True}, self.head, self.school)
        with _system_context(self.school["id"]) as ctx:
            self.scan = _storage.keep(ctx, "script.png", "image/png", _SCAN, purpose="marking.scan",
                                      default=(1, ["image/*"]))["id"]
        self.exam = self.call("marking.exam.set", {"title": "Chemistry", "questions": [
            {"no": "1", "most": 10}, {"no": "2(b)", "most": 15}]}, self.head, self.school)
        self.call("marking.candidate.add", {"exam": self.exam["id"], "candidates": [
            {"exam_number": "S0102/0007", "name": "Neema"}]}, self.head, self.school)

    def add(self):
        return self.call("marking.script.add", {"exam": self.exam["id"], "reader": "ai.read", "file": str(self.scan)},
                         self.head, self.school)

    def test_ai_reads_the_scan_and_doubts_go_to_review(self):
        with self.assertRaises(Conflict) as no:  # nobody has agreed to AI yet
            self.add()
        self.assertEqual(no.exception.code, "consent_needed")  # ai's own refusal, as it words it
        self.call("ai.consent.give", {}, self.head, self.school)
        self.eyes.reply = "Here it is: " + _json.dumps({
            "exam_number": "S0102/0007", "exam_number_confidence": 97, "total": 19, "total_confidence": 95,
            "marks": [{"no": "1", "mark": 8, "confidence": 96}, {"no": "2(b)", "mark": 11, "confidence": 60}]})
        s = self.add()
        asked = self.eyes.asked[-1]
        self.assertEqual(asked.images, (("image/png", _SCAN),))
        self.assertIn("2(b) (out of 15)", asked.prompt)
        self.assertEqual((s["source"], s["status"]), ("ai.read", "pending"))
        self.assertEqual([m["mark"] for m in s["marks"]], ["8", "11"])
        self.assertEqual([r["reason"] for r in s["review"]], ["low_confidence"])  # 2(b) at 60%
        self.eyes.reply = "I can't make this out."
        s = self.add()
        self.assertTrue(all(m["mark"] is None for m in s["marks"]))
