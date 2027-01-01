"""A handwritten exam number's candidate, and a teacher's own scheme file sorted into questions: made-up files."""
import io
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock
from xml.sax.saxutils import escape

from siliconie.marking.domain import matching, scheme, sheet
from siliconie.marking.domain.errors import Refused
from siliconie.marking.infrastructure import files


def people(*numbers):
    return [SimpleNamespace(exam_number=n) for n in numbers]


class WhoseNumber(unittest.TestCase):
    def who(self, read, *numbers, prefix=""):
        c = matching.closest(read, people(*numbers), prefix)
        return c and c.exam_number

    def test_a_number_read_a_little_wrong_finds_its_candidate(self):
        listed = ("CA-BCS-001", "CA-BCS-002", "CA-BCS-012")
        for read in ("CA-BCS-002", "ca bcs 002", "CA-8Zs-002", "CA-825-002", "CA/BCS/OO2"):
            self.assertEqual(self.who(read, *listed), "CA-BCS-002", read)

    def test_what_tells_candidates_apart_is_never_guessed(self):
        listed = ("CA-BCS-001", "CA-BCS-002")
        for read in ("CA-BCS-003", "CA-BCS-0", "002", "", "XX-YYY-002", "CA-BCS-1002"):
            self.assertIsNone(self.who(read, *listed), read)
        self.assertIsNone(self.who("CA-8CS-12", "CA-BCS-2", "CA-BCS-3"))  # 12 isn't 2
        self.assertIsNone(self.who("A0", "AO", "A-O"))  # two could be meant
        self.assertEqual(self.who("7", "7", "12"), "7")  # numbers with nothing in common

    def test_the_exams_own_beginning_wins(self):
        self.assertEqual(self.who("S01O2-0007", "S0102-0007", "S0102-0008", prefix="S0102-"), "S0102-0007")

    def test_a_typed_number_must_be_somebodys(self):
        listed = people("CA-BCS-002")
        self.assertIsNotNone(matching.same("ca bcs 002", listed))
        self.assertIsNone(matching.same("CA-8CS-002", listed))

    def test_what_a_reader_is_told(self):
        told = matching.looks(["CA-BCS-001", "CA-BCS-002"])
        self.assertIn('"CA-BCS-"', told)
        self.assertIn("3 characters", told)
        self.assertNotIn("002", told)  # nobody's own number
        self.assertIn("4 digits", matching.looks([], "S0102/", "####"))
        self.assertEqual(matching.looks(["1", "2"]), "")


def questions(**most):
    return [{"no": no, "most": str(m)} for no, m in most.items()]


EXAM = [{"no": "1", "most": "5"}, {"no": "2(a)", "most": "4"}, {"no": "2(b)(ii)", "most": "3"}]


def word(rows):
    def cell(t):
        return "<w:tc>" + "".join(f"<w:p><w:r><w:t>{escape(x)}</w:t></w:r></w:p>" for x in t.split("\n")) + "</w:tc>"
    body = "".join("<w:tr>" + "".join(cell(c) for c in row) + "</w:tr>" for row in rows)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:tbl>{body}</w:tbl></w:body></w:document>")
    return out.getvalue()


class SchemeFiles(unittest.TestCase):
    def test_a_workbook_with_a_row_for_each_question(self):
        data = sheet.workbook("Scheme", [
            ["Question", "Marks", "Expected answer", "Marking guidance", "Criteria"],
            [1, 5, "Plants make glucose & oxygen.", "Accept sugar", "Names the process (2)\nStates the products (3)"],
            ["Q2 (a)", 4, "Because of heat", "", "- One reason (4)"]])
        text, tables = files.opened(data)
        self.assertIn("glucose & oxygen", text)
        found, notes = scheme.table(tables[0], EXAM)
        self.assertEqual((found["1"]["answer"], found["1"]["guidance"]), ("Plants make glucose & oxygen.",
                                                                        "Accept sugar"))
        self.assertEqual([(c["text"], c["marks"]) for c in found["1"]["criteria"]],
                         [("Names the process", "2"), ("States the products", "3")])
        self.assertEqual(found["2(a)"]["answer"], "Because of heat")
        self.assertEqual(scheme.placed(found, notes, EXAM), [{"code": "not_in_the_file", "no": "2(b)(ii)"}])

    def test_a_workbook_as_excel_writes_it(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("xl/sharedStrings.xml", '<sst><si><t>Question</t></si><si><r><t>Ans</t></r><r><t xml:space='
                       '"preserve">wer</t></r></si><si><t>Rain</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c '
                       'r="B1" s="1"/><c r="C1" t="s"><v>1</v></c></row><row r="2"/><row r="3"><c r="A3"><v>1.0</v>'
                       '</c><c r="C3" t="s"><v>2</v></c></row></sheetData></worksheet>')
        rows = sheet.tables(out.getvalue())[0]
        self.assertEqual(rows[0], ["Question", "", "Answer"])
        self.assertEqual(rows[-1], ["1", "", "Rain"])
        self.assertEqual(scheme.table(rows, EXAM)[0]["1"]["answer"], "Rain")

    def test_a_row_for_each_criterion_with_its_words(self):
        text = ("Question,Criterion,Marks,Keywords,Expected answer\n1,Names the process,2,photosynthesis; light,Glucose\n"
                '1,States the products,3,"glucose, oxygen",\n2(a),Gives a reason,,,Heat\n')
        found, notes = scheme.table(files.opened(text.encode())[1][0], EXAM)
        self.assertEqual(found["1"]["criteria"][0], {"text": "Names the process", "marks": "2",
                                                     "keywords": ["photosynthesis", "light"]})
        self.assertEqual(len(found["1"]["criteria"]), 2)
        self.assertEqual(notes, [{"code": "line_without_marks", "no": "2(a)", "text": "Gives a reason"}])

    def test_a_word_table(self):
        text, tables = files.opened(word([["Question", "Answer", "Marks", "Criteria"],
                                          ["1", "Glucose", "5", "Names it (2)\nStates it (3)"],
                                          ["2(b)(ii)", "Rain", "3", ""]]))
        found, _notes = scheme.table(tables[0], EXAM)
        self.assertEqual((found["1"]["answer"], len(found["1"]["criteria"])), ("Glucose", 2))
        self.assertEqual(found["2(b)(ii)"]["answer"], "Rain")

    def test_headed_text(self):
        found, notes, before = scheme.headed(
            "Biology marking scheme\nAward half marks for partial answers.\nQuestion 1 [6 marks]\nExpected answer: Plants "
            "make glucose.\nGuidance: accept sugar\nCriteria:\n- Names the process (3)\n- States the products (3)\n"
            "Question 2(a)\n1. One reason for the change (4 marks)\nQuestion 9\nExpected answer: no\n", EXAM)
        self.assertEqual(scheme.general(before), "Award half marks for partial answers.")
        self.assertEqual((found["1"]["answer"], found["1"]["guidance"]), ("Plants make glucose.", "accept sugar"))
        self.assertEqual(found["2(a)"]["criteria"], [{"text": "One reason for the change", "marks": "4",
                                                      "keywords": []}])
        self.assertEqual({(n["code"], n["no"]) for n in scheme.placed(found, notes, EXAM)}, {
            ("not_on_the_exam", "9"), ("not_in_the_file", "2(b)(ii)"), ("criteria_above_the_most", "1"),
            ("file_has_other_marks", "1")})

    def test_points_that_go_on_page_numbers_and_a_table_at_the_end(self):
        exam = [{"no": "1", "most": "10"}, {"no": "2", "most": "10"}]
        found, notes, before = scheme.headed(
            "UE EXAMINATION\nMARKING SCHEME — EXAMINER'S COPY\nTotal Marks: 20\nAward partial credit.\n"
            "Question 1: Basic Concepts — 10 marks\nSuggested answer: An alphabet is a finite set of\nsymbols.\n"
            "Mark allocation:\n• Explains alphabet. (4 marks)\n• Gives a valid example and explains the\nterms. (6\n"
            "marks)\nAccept: Other valid examples.\n\n   Page 1\n\fQuestion 2: Automata — 10 marks\nMark allocation:\n"
            "• Defines it. (5 marks)\n• Explains it. (5\nmarks)\nMark Summary\nQuestion 1 2 Total\n", exam)
        self.assertEqual(found["1"]["question"], "Basic Concepts")
        self.assertEqual(found["1"]["answer"], "An alphabet is a finite set of\nsymbols.")
        self.assertEqual([c["marks"] for c in found["1"]["criteria"]], ["4", "6"])
        self.assertEqual(found["1"]["guidance"], "Other valid examples.")
        self.assertEqual([c["marks"] for c in found["2"]["criteria"]], ["5", "5"])
        self.assertEqual(scheme.general(before), "Total Marks: 20\nAward partial credit.")
        self.assertEqual(scheme.placed(found, notes, exam), [])

    def test_what_is_no_scheme(self):
        self.assertIsNone(scheme.headed("General notes only\nAward method marks.", EXAM))
        self.assertIsNone(scheme.table([["Name", "Age"], ["Asha", "12"]], EXAM))
        self.assertEqual(files.opened(b"\x00\x01\x02" * 50), ("", []))
        self.assertEqual(files.opened(b"PK\x03\x04 not a zip"), ("", []))
        with mock.patch.object(files.shutil, "which", return_value=None), self.assertRaises(Refused):
            files.opened(b"%PDF-1.4")
