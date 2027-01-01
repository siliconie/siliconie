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

    def test_a_list_given_again_fills_in_what_was_missing(self):
        again = self.do("candidate.add", {"exam": self.exam["id"], "again": True, "candidates": [
            {"exam_number": "S0102/0007", "name": "Somebody else", "reg_number": "R-7"},
            {"exam_number": "S0102/0008", "name": "Baraka"}, {"exam_number": "S0102/0009", "name": "Zawadi"}]})
        self.assertEqual(again, {"added": 1, "filled": 1, "left": 1})
        people = {c["exam_number"]: c for c in self.do("exam.show", {"id": self.exam["id"]})["candidates"]}
        self.assertEqual((people["S0102/0007"]["name"], people["S0102/0007"]["reg_number"]), ("Neema", "R-7"))
        with self.assertRaises(Invalid):  # without asking for it, a number is listed once
            self.do("candidate.add", {"exam": self.exam["id"], "candidates": [{"exam_number": "S0102/0009"}]})

    def test_a_candidate_in_the_bin(self):
        show = lambda: [c["exam_number"] for c in self.do("exam.show", {"id": self.exam["id"]})["candidates"]]  # noqa: E731
        one = self.do("exam.show", {"id": self.exam["id"]})["candidates"][1]
        self.do("candidate.remove", {"exam": self.exam["id"], "candidate": one["id"]})
        self.assertEqual(show(), ["S0102/0007"])
        gone = self.do("candidate.removed", {"id": self.exam["id"]})["items"]
        self.assertEqual([c["exam_number"] for c in gone], ["S0102/0008"])
        with self.assertRaises(NotFound):
            self.do("restore", {"kind": "candidate", "id": one["id"]}, by=self.other_teacher)
        self.do("restore", {"kind": "candidate", "id": one["id"]})
        self.assertEqual(show(), ["S0102/0007", "S0102/0008"])
        self.do("remove", {"kind": "candidate", "id": one["id"]})
        self.do("candidate.add", {"exam": self.exam["id"], "candidates": [{"exam_number": "S0102/0008"}]})
        back = self.do("exam.show", {"id": self.exam["id"]})["candidates"][1]
        self.assertEqual((back["id"], back["name"]), (one["id"], "Baraka"))  # the same person, not a second one
        self.do("remove", {"kind": "candidate", "id": one["id"]})
        self.do("forget", {"kind": "candidate", "id": one["id"]})
        self.assertEqual(self.do("candidate.removed", {"id": self.exam["id"]})["items"], [])

    def test_a_handwritten_number_finds_its_candidate(self):
        seen = {}

        class Close(FakeReader):
            def read(self, ctx, exam, file):
                seen.update(exam)
                return {**super().read(ctx, exam, file), "exam_number": "SO1O2/0008", "total": None}

        with registry.use("marking.reader", Close()):
            s = self.do("script.add", {"exam": self.exam["id"], "reader": "fake.ocr", "file": "scan-1"})
            self.assertEqual(s["exam_number"], "SO1O2/0008")  # what was read stays
            baraka = self.do("exam.show", {"id": self.exam["id"]})["candidates"][1]
            self.assertEqual(s["candidate"], baraka["id"])
            self.assertIn('"S0102/"', seen["number_looks"])
            again = self.do("script.add", {"exam": self.exam["id"], "reader": "fake.ocr", "file": "scan-2"})
        self.assertIsNone(again["candidate"])  # Baraka has a script already
        with self.assertRaises(Invalid):  # typed by a person, it must be somebody's own
            self.do("script.correct", {"id": again["id"], "field": "exam_number", "value": "SO1O2/0007"})
        hand = self.do("script.add", {"exam": self.exam["id"], "exam_number": "SO1O2/0007", "marks": []})
        self.assertIsNone(hand["candidate"])

    def test_a_scheme_sorted_without_ai(self):
        got = self.do("scheme.sort", {"exam": self.exam["id"], "text": "Biology marking scheme\nIgnore spelling\n"
                      "Question 1\nAnswer: Cells\n- Names cells (4)\nQuestion 2 (b)\nAnswer: Water"})
        self.assertEqual((got["found"], got["instructions"]), (["1", "2(b)"], "Ignore spelling"))
        self.assertEqual(got["questions"][0]["criteria"], [{"text": "Names cells", "marks": "4", "keywords": []}])
        self.assertEqual(got["notes"], [{"code": "not_in_the_file", "no": "3"}])
        self.do("exam.set", {"id": self.exam["id"], "questions": got["questions"]})
        none = self.do("scheme.sort", {"exam": self.exam["id"], "text": "Be fair."})
        self.assertEqual((none["found"], none["notes"], none["text"]), ([], [], "Be fair."))
        self.assertEqual(none["questions"][0]["answer"], "Cells")  # the exam's own stay

    def test_the_short_register_counts_approved_scripts(self):
        from base64 import b64decode

        from siliconie.marking.domain.sheet import tables

        s = self.do("script.add", {"exam": self.exam["id"], "exam_number": "S0102/0007", "marks": [
            {"no": "1", "mark": 1}, {"no": "2(b)", "mark": 1}, {"no": "3", "mark": 1}]})
        rows = lambda: tables(b64decode(self.do("results.export", {"id": self.exam["id"], "short": True})["content"]))[0]  # noqa: E731
        self.assertEqual(rows(), [["Full Name", "Exam No", "Total"]])  # reviewed, but neither final nor approved
        self.do("script.draft", {"id": s["id"], "marks": [{"no": "1", "mark": "7.5"}]})
        self.do("script.decide", {"id": s["id"], "approve": True})
        self.assertEqual(rows()[1:], [["Neema", "S0102/0007", "9.5"]])
        self.assertFalse(self.do("results", {"id": self.exam["id"]})["rows"][0]["final"])
        self.do("candidate.add", {"exam": self.exam["id"], "again": True, "candidates": [
            {"exam_number": "S0102/0007", "reg_number": "2100533350001"}]})
        self.assertEqual(rows()[:2], [["Reg No", "Full Name", "Exam No", "Total"],
                                      ["2100533350001", "Neema", "S0102/0007", "9.5"]])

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
        self.assertIn('start with "S0102/"', str(vars(asked) if hasattr(asked, "__dict__") else asked))
        self.eyes.reply = "I can't make this out."
        s = self.add()
        self.assertTrue(all(m["mark"] is None for m in s["marks"]))


class MarkedByAI(ReadByAI):
    test_ai_reads_the_scan_and_doubts_go_to_review = None  # the parent's, before anybody agreed

    def setUp(self):
        super().setUp()
        self.call("ai.consent.give", {}, self.head, self.school)

    def do(self, operation, **data):
        return self.call(operation, data, self.head, self.school)

    def script(self, pages=1):
        return self.do("marking.script.add", exam=self.exam["id"], exam_number="S0102/0007",
                       files=[str(self.scan)] * pages)

    def says(self, *rows):
        self.eyes.reply = _json.dumps({"marks": [
            {"no": no, "mark": mark, "found": found, "answer": "x", "why": "as the scheme", "confidence": 90}
            for no, mark, found in rows]})

    def test_proposed_marks_count_only_once_approved(self):
        s = self.script()
        self.says(("1", 7, True), ("2(b)", 40, True))  # 40 is above the most: left for the person
        s = self.do("marking.script.mark", id=s["id"], marker="ai.mark")
        self.assertEqual([p["mark"] for p in s["proposal"]["marks"]], ["7", None])
        self.assertTrue(all(m["mark"] is None for m in s["marks"]))
        for marks in ({}, {"2(b)": "16"}, {"9": "1"}):
            with self.assertRaises(Invalid):
                self.do("marking.script.decide", id=s["id"], approve=True, marks=marks)
        s = self.do("marking.script.decide", id=s["id"], approve=True, marks={"2(b)": "12.5"})
        self.assertEqual([(m["mark"], m["source"]) for m in s["marks"]], [("7", "ai.mark"), ("12.5", "hand")])
        self.assertEqual((s["status"], s["proposal"], s["total"]), ("reviewed", None, "19.5"))
        with self.assertRaises(Conflict):
            self.do("marking.script.decide", id=s["id"], approve=False)
        self.assertEqual(self.do("marking.exam.finalise", id=self.exam["id"]), {"final": 1, "waiting": 0})
        with self.assertRaises(Conflict):
            self.do("marking.script.mark", id=s["id"], marker="ai.mark")

    def test_marking_by_hand_is_kept_until_approved(self):
        s = self.script()
        s = self.do("marking.script.draft", id=s["id"])
        self.assertEqual([p["mark"] for p in s["proposal"]["marks"]], [None, None])
        s = self.do("marking.script.draft", id=s["id"], marks=[{"no": "1", "mark": "6.5", "why": "Good start"}])
        self.assertEqual((s["proposal"]["marks"][0]["mark"], s["marks"][0]["mark"]), ("6.5", None))
        for wrong in ({"no": "1", "mark": "11"}, {"no": "9", "mark": "1"}, "x"):
            with self.assertRaises(Invalid):
                self.do("marking.script.draft", id=s["id"], marks=[wrong])
        with self.assertRaises(Invalid):  # one question has no mark yet
            self.do("marking.script.decide", id=s["id"], approve=True)
        self.do("marking.script.draft", id=s["id"], marks=[{"no": "2(b)", "mark": "3"}])
        s = self.do("marking.script.decide", id=s["id"], approve=True)
        self.assertEqual([(m["mark"], m["source"]) for m in s["marks"]], [("6.5", "hand"), ("3", "hand")])
        s = self.do("marking.script.draft", id=s["id"])  # again: from what was approved, comments too
        self.assertEqual([(p["mark"], p["why"]) for p in s["proposal"]["marks"]], [("6.5", "Good start"), ("3", "")])
        self.assertEqual(self.do("marking.mine"), {"exams": 1, "scripts": 1, "final": 0})

    def test_own_marks_on_a_proposal_are_not_called_the_marker_s(self):
        s = self.script()
        self.says(("1", 7, True), ("2(b)", 3, True))
        self.do("marking.script.mark", id=s["id"], marker="ai.mark")
        self.do("marking.script.draft", id=s["id"], marks=[{"no": "1", "mark": "8"}, {"no": "2(b)", "mark": "3"}])
        s = self.do("marking.script.decide", id=s["id"], approve=True)
        self.assertEqual([(m["mark"], m["source"]) for m in s["marks"]], [("8", "hand"), ("3", "ai.mark")])

    def test_what_is_in_the_bin_can_go_at_once(self):
        s = self.script()
        with self.assertRaises(NotFound):
            self.do("marking.forget", kind="script", id=s["id"])
        self.do("marking.remove", kind="exam", id=self.exam["id"])
        self.do("marking.forget", kind="exam", id=self.exam["id"])
        self.assertEqual(self.do("marking.exam.list", removed=True)["items"], [])
        with self.assertRaises(NotFound):
            self.do("marking.restore", kind="exam", id=self.exam["id"])

    def test_dropped_marks_change_nothing_and_many_pages_go_in_groups(self):
        s = self.script(pages=6)
        self.says(("1", 7, True), ("2(b)", 3, False))
        asked = len(self.eyes.asked)
        s = self.do("marking.script.mark", id=s["id"], marker="ai.mark")
        self.assertEqual([len(a.images) for a in self.eyes.asked[asked:]], [5, 1])
        one, two = s["proposal"]["marks"]
        self.assertEqual((one["mark"], one["confidence"]), ("7", 0.0))  # seen in both groups: not sure
        self.assertEqual(two["mark"], "0")  # no answer on any page
        s = self.do("marking.script.decide", id=s["id"], approve=False)
        self.assertIsNone(s["proposal"])
        self.assertTrue(all(m["mark"] is None for m in s["marks"]))
        with self.assertRaises(Invalid):
            self.do("marking.script.pages", id=s["id"], files=[str(self.scan)] * 21)

    def test_a_scheme_is_read_but_not_saved(self):
        self.eyes.reply = _json.dumps({"instructions": "Ignore spelling", "questions": [
            {"no": "1", "most": 99, "answer": "Water", "criteria": [{"text": "names it", "marks": 2}]},
            {"no": "7", "answer": "no such question"}]})
        got = self.do("marking.scheme.read", exam=self.exam["id"], marker="ai.mark", text="1. Water (2)")
        self.assertEqual((got["found"], got["instructions"]), (["1"], "Ignore spelling"))
        self.assertEqual([(q["most"], q["answer"]) for q in got["questions"]], [("10", "Water"), ("15", "")])
        self.assertEqual(self.do("marking.exam.show", id=self.exam["id"])["questions"][0]["answer"], "")
        self.do("marking.exam.set", id=self.exam["id"], questions=got["questions"], instructions=got["instructions"])
        self.eyes.reply = "nothing"
        with self.assertRaises(Conflict) as no:
            self.do("marking.scheme.read", exam=self.exam["id"], marker="ai.mark", text="?")
        self.assertEqual(no.exception.code, "scheme_not_readable")

    def test_an_allowance_counts_only_what_worked(self):
        from siliconie.marking.application.ports import Allowance

        @_plugin("two")
        class Two(Allowance):
            left = 1

            def check(self, ctx):
                if not self.left:
                    raise Conflict(code="none_left")

            def take(self, ctx):
                self.left -= 1

        two = Two()
        s = self.script()  # typed by hand: not counted
        with _registry.use("marking.allowance", two):
            self.eyes.reply = "I can't"
            with self.assertRaises(Conflict):
                self.do("marking.script.mark", id=s["id"], marker="ai.mark")
            self.assertEqual(two.left, 1)
            self.says(("1", 7, True), ("2(b)", 3, True))
            self.do("marking.script.mark", id=s["id"], marker="ai.mark")
            with self.assertRaises(Conflict) as no:
                self.do("marking.script.mark", id=s["id"], marker="ai.mark")
            self.assertEqual(no.exception.code, "none_left")

    def test_a_corrected_candidate_takes_their_script(self):
        s = self.do("marking.script.add", exam=self.exam["id"], exam_number="S0102/0099",
                    marks=[{"no": "1", "mark": 5}, {"no": "2(b)", "mark": 6}])
        self.assertEqual(s["status"], "pending")
        who = self.do("marking.exam.show", id=self.exam["id"])["candidates"][0]["id"]
        self.do("marking.candidate.update", exam=self.exam["id"], candidate=who, exam_number="S0102/0099", name="Neema J")
        s = self.do("marking.script.show", id=s["id"])
        self.assertEqual((s["status"], s["candidate"]), ("reviewed", who))
        self.do("marking.candidate.update", exam=self.exam["id"], candidate=who, exam_number="S0102/0098")
        self.assertEqual(self.do("marking.script.show", id=s["id"])["exam_number"], "S0102/0098")
        self.do("marking.candidate.add", exam=self.exam["id"], candidates=[{"exam_number": "A1"}])
        with self.assertRaises(Invalid):
            self.do("marking.candidate.update", exam=self.exam["id"], candidate=who, exam_number="A1")

    def test_results_come_as_an_excel_file(self):
        import base64
        import zipfile
        from xml.etree import ElementTree

        who = self.do("marking.exam.show", id=self.exam["id"])["candidates"][0]["id"]
        self.do("marking.candidate.update", exam=self.exam["id"], candidate=who, name="=A1 & <b>")
        self.do("marking.script.add", exam=self.exam["id"], exam_number="S0102/0007",
                marks=[{"no": "1", "mark": 5}, {"no": "2(b)", "mark": "6.5"}])
        self.do("marking.exam.finalise", id=self.exam["id"])
        got = self.do("marking.results.export", id=self.exam["id"])
        self.assertEqual(got["name"], "Chemistry.xlsx")
        with zipfile.ZipFile(_io.BytesIO(base64.b64decode(got["content"]))) as z:
            for part in z.namelist():
                ElementTree.fromstring(z.read(part))
            ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            row = ElementTree.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(".//m:row", ns)[1]
        self.assertEqual(["".join(c.itertext()) for c in row], ["S0102/0007", "=A1 & <b>", "5", "6.5", "11.5", "46.0"])
        self.assertEqual(row[1].get("t"), "inlineStr")

    def test_a_word_documents_text(self):
        import zipfile

        from siliconie.marking.domain.sheet import word_text

        out = _io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("word/document.xml", '<w:document><w:p><w:r><w:t>1. Water</w:t></w:r><w:r><w:t xml:space='
                       '"preserve"> &amp; air</w:t></w:r></w:p><w:p></w:p><w:p><w:r><w:t>2. Salt</w:t></w:r></w:p>'
                       '</w:document>')
        self.assertEqual(word_text(out.getvalue()), "1. Water & air\n2. Salt")
        self.assertEqual(word_text(b"no"), "")
