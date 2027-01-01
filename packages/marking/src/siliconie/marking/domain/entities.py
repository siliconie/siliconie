"""Marking. An examiner sets up an exam: its questions, each with its most marks and how it's marked. Candidates are
listed by their exam number. Each answer script (a booklet) gets marks per question, typed by hand or read from a
scan by a reader that says how sure it is. Anything doubtful goes to a review queue: a mark the reader wasn't sure
of, a mark above the question's most, a total that doesn't add up, an exam number nobody has. A person settles
each, and only then can the script be made final. An exam is the examiner's own: others in the place see only how
much marking was done, never the marks."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

PENDING, REVIEWED, FINAL = "pending", "reviewed", "final"
HAND = "hand"
LOW_CONFIDENCE, INVALID = "low_confidence", "invalid"
MOST_QUESTIONS = 100
MOST_CANDIDATES = 2000
MOST_PAGES = 20  # of one script
TRASH_DAYS = 7


@dataclass
class Exam:
    id: UUID
    container_id: UUID
    examiner: UUID
    title: str
    subject: str = ""
    class_label: str = ""
    held_on: date | None = None
    questions: list[dict] = field(default_factory=list)  # [{"no", "most", "question", "criteria", "answer",
    #                                                       "guidance"}]
    instructions: str = ""  # how the whole exam is marked
    reg_prefix: str = ""  # how this exam's registration numbers begin and look, for the app to help typing them
    reg_mask: str = ""
    created_at: datetime | None = None
    removed_at: datetime | None = None


@dataclass
class Candidate:
    id: UUID
    exam_id: UUID
    exam_number: str  # the school's own, never reformatted
    name: str = ""
    reg_number: str = ""
    removed_at: datetime | None = None


@dataclass
class Script:
    id: UUID
    exam_id: UUID
    container_id: UUID
    candidate_id: UUID | None = None
    exam_number: str = ""
    exam_number_confidence: float | None = None
    marks: list[dict] = field(default_factory=list)  # [{"no", "most", "mark", "confidence", "source"}]
    total_read: str | None = None  # the total written on the script, if any
    total_confidence: float | None = None
    review: list[dict] = field(default_factory=list)  # [{"field", "reason", "value", "by", "at"}]
    status: str = PENDING
    source: str = HAND
    file: str = ""  # the scan, kept by storage
    files: list[str] = field(default_factory=list)  # its pages in order, when there are several
    proposal: dict = field(default_factory=dict)  # marks a marker proposes, until a person approves or drops them:
    #                                {"by", "at", "marks": [{"no", "mark", "answer", "why", "confidence"}]}
    added_by: UUID | None = None
    created_at: datetime | None = None
    removed_at: datetime | None = None
