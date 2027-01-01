"""A teacher's own marking scheme file, sorted into the exam's questions without AI. Two layouts are understood:

- a table with a Question column and any of Marks, Question text, Expected answer, Guidance, Criteria (one on each line,
  "text (2)"), or with a row for each criterion (Criterion, Marks, Keywords) and the question repeated;
- text where "Question 2(b)" begins a block, and inside it "Expected answer:", "Guidance:", "Criteria:" and points that
  end in their marks, such as "- Defines the term (2)".

Nothing is guessed: what couldn't be placed is said in the notes, and the exam's own marks are kept."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

HEADINGS = {
    "no": {"question", "questionno", "questionnumber", "qno", "qn", "q", "no", "number", "item"},
    "most": {"marks", "mark", "maxmarks", "maxmark", "totalmarks", "score", "points", "pts"},
    "question": {"questiontext", "questionstatement", "stem"},
    "answer": {"expectedanswer", "answer", "modelanswer", "expected", "solution", "correctanswer", "suggestedanswer"},
    "guidance": {"markingguidance", "guidance", "notes", "note", "acceptable", "alternatives", "remarks"},
    "criteria": {"criteria", "markingcriteria", "markingpoints", "markallocation", "rubric", "markbreakdown"},
    "criterion": {"criterion", "markingpoint", "point", "description", "criteriondescription"},
    "keywords": {"keywords", "keyword"},
}
LABELS = {k: re.compile(rf"^\s*(?:{v})\s*[:\-–]\s*(.*)$", re.I) for k, v in {
    "answer": r"suggested answers?|expected answers?|model answers?|correct answers?|solution|answers?",
    "guidance": r"marking guidance|guidance|guide|notes?|accept|alternatives?|remarks?",
    "criteria": r"marking criteria|criteria|marking points?|mark allocation|rubric|marks? breakdown",
    "question": r"question text|question statement|stem",
}.items()}
HEAD = re.compile(r"^\s*(?:question|qn|q)\s*\.?\s*[:\-]?\s*(\d+(?:\s*\(\s*[a-z0-9]+\s*\))*)\s*(?:[:.\-–)]\s*|\s+|$)(.*)$",
                  re.I)
NUMBER = r"(\d{1,5}(?:\.\d{1,3})?)"
IN_BRACKETS = re.compile(rf"[(\[]\s*{NUMBER}\s*(?:marks?|mks?|m|pts?)?\s*[)\]]\s*$", re.I)
AFTER_DASH = re.compile(rf"\s[-–—:]\s*{NUMBER}\s*(?:marks?|mks?)\s*$", re.I)
ALONE = re.compile(rf"^{NUMBER}\s*(?:marks?|mks?)\s*$", re.I)
BULLET = re.compile(r"^\s*(?:[-•*·–]+|\d+[.)]|[a-z]\))\s*")
PAGE = re.compile(r"^\s*(?:page\s+\d+(?:\s+of\s+\d+)?|\d+\s*/\s*\d+)\s*$", re.I)
ENDS = re.compile(r"^\s*(?:marks?\s+summary|summary\s+of\s+marks|end\s+of\s+(?:the\s+)?marking\s+scheme)\b", re.I)
MOST_LINE = 2000  # longer lines are cut: no pattern runs over a whole file

Found = dict[str, dict[str, Any]]
Note = dict[str, str]


def _marks(value: Any) -> str | None:
    m = re.match(rf"^\s*{NUMBER}\s*(?:marks?|mks?|m|pts?)?\s*$", str(value or "")[:40], re.I)
    return format(Decimal(m.group(1)).normalize(), "f") if m else None


def _no(value: Any) -> str:
    """'Q2 (b)(ii)', 'Question 2(b)(ii)' and '2.(b)(ii)' are the same question."""
    t = re.sub(r"^(question|qn|q)\s*\.?\s*[:\-]?\s*", "", str(value or "")[:60].strip().lower())
    return re.sub(r"[\s.]", "", re.sub(r"\.0$", "", t))


def _point(line: str) -> dict[str, Any] | None:
    """'- Defines the term (2)' as a criterion; None when the line has no marks."""
    text = BULLET.sub("", line, count=1).strip()
    for pattern in (IN_BRACKETS, AFTER_DASH):
        m = pattern.search(text)
        if m and text[:m.start()].strip():
            return {"text": text[:m.start()].strip(" -–:"), "marks": _marks(m.group(1)), "keywords": []}
    return None


def _blank() -> dict[str, Any]:
    return {"question": "", "answer": "", "guidance": "", "criteria": []}


def table(rows: list[list[str]], questions: list[dict[str, Any]]) -> tuple[Found, list[Note]] | None:
    """What a table says of each question; None when it has no Question column."""
    at, cols = -1, {}
    for i, row in enumerate(rows[:15]):
        here: dict[str, int] = {}
        for j, cell in enumerate(row):
            key = re.sub(r"[^a-z0-9]", "", cell[:60].lower())
            for name, words in HEADINGS.items():
                if key in words:
                    here.setdefault(name, j)
        if "no" in here and len(here) >= 2:
            at, cols = i, here
            break
    if at < 0:
        return None
    own = {_no(q["no"]): q["no"] for q in questions}
    found: Found = {}
    notes: list[Note] = []
    for row in rows[at + 1:]:
        cell = {name: row[j].strip() if j < len(row) else "" for name, j in cols.items()}
        if not cell["no"]:
            continue
        no = own.get(_no(cell["no"]))
        if no is None:
            notes.append({"code": "not_on_the_exam", "no": cell["no"][:40]})
            continue
        q = found.setdefault(no, _blank())
        for k in ("question", "answer", "guidance"):
            q[k] = q[k] or cell.get(k, "")
        if "criterion" in cols:
            if cell["criterion"]:
                marks = _marks(cell.get("most"))
                if marks is None:
                    notes.append({"code": "line_without_marks", "no": no, "text": cell["criterion"][:60]})
                else:
                    words = [w.strip() for w in re.split(r"[;,]", cell.get("keywords", "")) if w.strip()]
                    q["criteria"].append({"text": cell["criterion"], "marks": marks, "keywords": words})
            continue
        q["said"] = _marks(cell.get("most"))
        for line in cell.get("criteria", "").splitlines():
            point = _point(line[:MOST_LINE])
            if point:
                q["criteria"].append(point)
            elif line.strip():
                if q["criteria"]:
                    q["criteria"][-1]["text"] += " " + line.strip()
                else:
                    notes.append({"code": "line_without_marks", "no": no, "text": line.strip()[:60]})
    return (found, notes) if found else None


def headed(text: str, questions: list[dict[str, Any]]) -> tuple[Found, list[Note], list[str]] | None:
    """What a text says under each "Question N", and the lines before the first; None when it has no such headings."""
    own = {_no(q["no"]): q["no"] for q in questions}
    found: Found = {}
    notes: list[Note] = []
    before: list[str] = []
    q: dict[str, Any] | None = None
    no, field, waiting, begun = "", "guidance", "", False

    def drop() -> None:
        nonlocal waiting
        if waiting:
            notes.append({"code": "line_without_marks", "no": no, "text": waiting[:60]})
        waiting = ""

    for raw in text.replace("\f", "\n").splitlines():
        line = raw.strip()[:MOST_LINE]
        if not line or PAGE.match(line):
            continue
        if ENDS.match(line):
            drop()
            q = None
            continue
        head = HEAD.match(line)
        if head:
            drop()
            begun, q = True, None
            its = own.get(_no(head.group(1)))
            if its is None:
                notes.append({"code": "not_on_the_exam", "no": head.group(1).strip()})
                continue
            if its in found:  # again, such as in a table of marks at the end
                continue
            no, field, q = its, "guidance", _blank()
            found[no] = q
            rest = head.group(2).strip()
            tail = IN_BRACKETS.search(rest) or AFTER_DASH.search(rest) or ALONE.match(rest)
            if tail:
                q["said"], rest = _marks(tail.group(1)), rest[:tail.start()].strip(" -–—:")
            q["question"] = rest
            continue
        if q is None:
            if not begun:
                before.append(line)
            continue
        label = next(((k, m) for k, r in LABELS.items() if (m := r.match(line))), None)
        if label:
            drop()
            field, rest = label[0], label[1].group(1).strip()
            if field == "criteria":
                point = _point(rest) if rest else None
                if point:
                    q["criteria"].append(point)
            elif rest:
                q[field] = f"{q[field]}\n{rest}".strip()
            continue
        bullet = bool(BULLET.match(line))
        if field == "criteria":
            if bullet:
                drop()
                waiting = line
            elif waiting:
                waiting = f"{waiting} {line}"[:MOST_LINE]  # a point that goes on: "... (2" and "marks)"
            else:
                if q["criteria"]:
                    q["criteria"][-1]["text"] += " " + line
                continue
            point = _point(waiting)
            if point:
                q["criteria"].append(point)
                waiting = ""
            continue
        point = _point(line) if bullet else None
        if point:  # points with marks, without "Criteria:" before them
            q["criteria"].append(point)
            field = "criteria"
        else:
            q[field] = f"{q[field]}\n{line}".strip()
    drop()
    return (found, notes, before) if found else None


def general(before: list[str]) -> str:
    """The instructions for the whole scheme: what comes after its title."""
    for i, line in enumerate(before[:5]):
        if re.search(r"marking\s+scheme", line, re.I):
            return "\n".join(before[i + 1:])
    return "\n".join(before[1:])


def placed(found: Found, notes: list[Note], questions: list[dict[str, Any]]) -> list[Note]:
    """The notes, with what the exam and the file disagree on."""
    out = list(notes)
    for q in questions:
        f = found.get(q["no"])
        if f is None:
            out.append({"code": "not_in_the_file", "no": q["no"]})
            continue
        total = sum((Decimal(c["marks"]) for c in f["criteria"]), Decimal("0"))
        if total > Decimal(q["most"]):
            out.append({"code": "criteria_above_the_most", "no": q["no"], "marks": format(total.normalize(), "f"),
                        "most": q["most"]})
        if f.get("said") and Decimal(f["said"]) != Decimal(q["most"]):
            out.append({"code": "file_has_other_marks", "no": q["no"], "marks": f["said"], "most": q["most"]})
    return out
