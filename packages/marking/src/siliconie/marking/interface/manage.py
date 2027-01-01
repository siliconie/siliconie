"""Marking (``manage``): an examiner's own exams, candidates and scripts, the review queue, final marks and results;
and, for whoever oversees, how much marking was done (never the marks)."""
from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass, field, fields
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import marking
from ..application.ports import markers, now, readers, refusals, store
from ..domain import entities as e

MANAGE = ["manage"]
MARK, OVERSEE = "marking.mark", "marking.oversee"
PERMISSIONS = [MARK, OVERSEE]


def exam_shape(x: e.Exam) -> dict[str, Any]:
    return {"id": x.id, "title": x.title, "subject": x.subject, "class_label": x.class_label, "held_on": x.held_on,
            "questions": x.questions, "instructions": x.instructions, "reg_prefix": x.reg_prefix,
            "reg_mask": x.reg_mask, "created_at": x.created_at, "removed_at": x.removed_at}


def script_shape(s: e.Script) -> dict[str, Any]:
    return {"id": s.id, "exam": s.exam_id, "candidate": s.candidate_id, "exam_number": s.exam_number,
            "exam_number_confidence": s.exam_number_confidence, "marks": s.marks,
            "total": str(marking.total(s)), "total_read": s.total_read, "total_confidence": s.total_confidence,
            "review": s.review, "open": [r for r in s.review if r.get("value") is None], "status": s.status,
            "source": s.source, "file": s.file, "files": s.files or [f for f in [s.file] if f],
            "proposal": s.proposal or None, "created_at": s.created_at, "removed_at": s.removed_at}


@dataclass
class Bin:
    removed: bool = False  # the bin instead


@query("marking.exam.list", permission=MARK, audiences=MANAGE)
def exam_list(ctx: Context, data: Bin) -> dict[str, Any]:
    return {"items": [exam_shape(x) for x in store().exams.of(ctx.container.id, ctx.actor.id,
                                                               removed=data.removed)]}


@dataclass
class ExamSet:
    id: UUID | None = None
    title: str | None = None
    subject: str | None = None
    class_label: str | None = None
    held_on: str | None = None
    questions: list[dict[str, Any]] | None = None  # [{"no", "most", "question", "answer", "guidance",
    #                                                 "criteria": [{"text", "marks", "keywords"}]}]
    instructions: str | None = None  # how the whole exam is marked
    reg_prefix: str | None = None  # how registration numbers begin, and their pattern, to help typing them
    reg_mask: str | None = None


@command("marking.exam.set", permission=MARK, audiences=MANAGE)
def exam_set(ctx: Context, data: ExamSet) -> dict[str, Any]:
    given = {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}
    with refusals():
        return exam_shape(marking.set_exam(ctx, data.id, given))


@dataclass
class One:
    id: UUID


@query("marking.exam.show", permission=MARK, audiences=MANAGE)
def exam_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        x = marking.exam(ctx, data.id)
    return {**exam_shape(x), "candidates": [{"id": c.id, "exam_number": c.exam_number, "name": c.name,
                                             "reg_number": c.reg_number} for c in store().candidates.of(x.id)]}


@dataclass
class Candidates:
    exam: UUID
    candidates: list[dict[str, Any]]  # [{"exam_number", "name", "reg_number"}]
    again: bool = False  # some may be listed already: they stay, and only what they lack is filled in


@command("marking.candidate.add", permission=MARK, audiences=MANAGE)
def candidate_add(ctx: Context, data: Candidates) -> dict[str, Any]:
    with refusals():
        return marking.add_candidates(ctx, data.exam, data.candidates, data.again)


@dataclass
class Candidate:
    exam: UUID
    candidate: UUID


@command("marking.candidate.remove", permission=MARK, audiences=MANAGE)
def candidate_remove(ctx: Context, data: Candidate) -> dict[str, Any]:
    with refusals():
        marking.remove_candidate(ctx, data.exam, data.candidate)
    return {"removed": True}


@query("marking.candidate.removed", permission=MARK, audiences=MANAGE)
def candidate_removed(ctx: Context, data: One) -> dict[str, Any]:
    """An exam's candidates in the bin."""
    with refusals():
        x = marking.exam(ctx, data.id)
    return {"items": [{"id": c.id, "exam_number": c.exam_number, "name": c.name, "reg_number": c.reg_number,
                       "removed_at": c.removed_at} for c in store().candidates.of(x.id, removed=True)]}


@dataclass
class CandidateChange:
    exam: UUID
    candidate: UUID
    exam_number: str | None = None
    name: str | None = None
    reg_number: str | None = None


@command("marking.candidate.update", permission=MARK, audiences=MANAGE)
def candidate_update(ctx: Context, data: CandidateChange) -> dict[str, Any]:
    """Correct a candidate. A script waiting under their number is matched to them."""
    given = {k: v for k in ("exam_number", "name", "reg_number") if (v := getattr(data, k)) is not None}
    with refusals():
        c = marking.change_candidate(ctx, data.exam, data.candidate, given)
    return {"id": c.id, "exam_number": c.exam_number, "name": c.name, "reg_number": c.reg_number}


@dataclass
class Nothing:
    pass


@query("marking.readers", permission=MARK, audiences=MANAGE)
def reader_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """What can read scanned scripts here, besides typing marks by hand."""
    return {"items": [{"key": r.key, "label": str(r.label)} for r in readers()],
            "markers": [{"key": r.key, "label": str(r.label)} for r in markers()]}


@dataclass
class AddScript:
    exam: UUID
    reader: str = ""  # empty: typed by hand
    file: str = ""  # the scan, for a reader
    files: list[str] | None = None  # or its pages in order, the first with the marks; at most 20
    exam_number: str = ""
    marks: list[dict[str, Any]] | None = None  # [{"no", "mark"}], by hand
    total: str | None = None  # the total written on the script, to check against


@command("marking.script.add", permission=MARK, audiences=MANAGE)
def script_add(ctx: Context, data: AddScript) -> dict[str, Any]:
    """Add a script: anything doubtful goes to review."""
    with refusals():
        return script_shape(marking.add_script(ctx, data.exam, vars(data)))


@dataclass
class Pages:
    id: UUID
    files: list[str]  # all its pages, in order


@command("marking.script.pages", permission=MARK, audiences=MANAGE)
def script_pages(ctx: Context, data: Pages) -> dict[str, Any]:
    """Set a script's pages."""
    with refusals():
        return script_shape(marking.set_pages(ctx, data.id, data.files))


@query("marking.script.show", permission=MARK, audiences=MANAGE)
def script_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return script_shape(marking.script(ctx, data.id)[1])


@dataclass
class Mark:
    id: UUID
    marker: str  # a key from marking.readers' markers, such as ai.mark


@command("marking.script.mark", permission=MARK, audiences=MANAGE)
def script_mark(ctx: Context, data: Mark) -> dict[str, Any]:
    """Have the written answers marked against the scheme. The marks are only proposed."""
    with refusals():
        return script_shape(marking.propose(ctx, data.id, data.marker))


@dataclass
class Draft:
    id: UUID
    marks: list[dict[str, Any]] = field(default_factory=list)  # [{"no", "mark", "why"}]: what is left out stays


@command("marking.script.draft", permission=MARK, audiences=MANAGE)
def script_draft(ctx: Context, data: Draft) -> dict[str, Any]:
    """Start marking the answers by hand, or keep your own marks and comments on what is proposed. They count once you
    approve them."""
    with refusals():
        return script_shape(marking.draft(ctx, data.id, data.marks))


@dataclass
class Decide:
    id: UUID
    approve: bool
    marks: dict[str, str] = field(default_factory=dict)  # the examiner's own marks where they differ: {"2(b)": "3"}


@command("marking.script.decide", permission=MARK, audiences=MANAGE)
def script_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    """Approve the proposed marks, changed where needed, or drop them."""
    with refusals():
        return script_shape(marking.decide(ctx, data.id, data.approve, data.marks))


@dataclass
class Scheme:
    exam: UUID
    marker: str
    files: list[str] = field(default_factory=list)  # pictures or Word documents kept by storage
    text: str = ""  # or the scheme's own text


@command("marking.scheme.read", permission=MARK, audiences=MANAGE)
def scheme_read(ctx: Context, data: Scheme) -> dict[str, Any]:
    """Read a marking scheme into the exam's questions, to check and save with marking.exam.set."""
    with refusals():
        return marking.read_scheme(ctx, data.exam, data.marker, data.files, data.text)


@dataclass
class SchemeFile:
    exam: UUID
    file: str = ""  # a PDF, Word, Excel, CSV or text file kept by storage
    text: str = ""  # or the scheme's own text


@query("marking.scheme.sort", permission=MARK, audiences=MANAGE)
def scheme_sort(ctx: Context, data: SchemeFile) -> dict[str, Any]:
    """Put a marking scheme file under the exam's questions, without AI, to check and save with marking.exam.set.
    ``found`` is empty when nothing in it could be placed."""
    with refusals():
        return marking.sort_scheme(ctx, data.exam, data.file, data.text)


@dataclass
class Scripts:
    exam: UUID
    status: str = ""
    removed: bool = False


@query("marking.script.list", permission=MARK, audiences=MANAGE)
def script_list(ctx: Context, data: Scripts) -> dict[str, Any]:
    with refusals():
        x = marking.exam(ctx, data.exam)
    found = store().scripts.of(x.id, removed=data.removed)
    return {"items": [script_shape(s) for s in found if not data.status or s.status == data.status]}


@query("marking.review", permission=MARK, audiences=MANAGE)
def review(ctx: Context, data: One) -> dict[str, Any]:
    """An exam's review queue: every doubtful thing still open, oldest script first."""
    with refusals():
        x = marking.exam(ctx, data.id)
    items = [{"script": s.id, "exam_number": s.exam_number, **r} for s in store().scripts.of(x.id)
             for r in s.review if r.get("value") is None]
    return {"items": items}


@dataclass
class Correct:
    id: UUID
    field: str  # exam_number, total, or question:<no>
    value: str


@command("marking.script.correct", permission=MARK, audiences=MANAGE)
def correct(ctx: Context, data: Correct) -> dict[str, Any]:
    with refusals():
        return script_shape(marking.correct(ctx, data.id, data.field, data.value))


@command("marking.script.finalise", permission=MARK, audiences=MANAGE)
def finalise(ctx: Context, data: One) -> dict[str, Any]:
    """Make a script's marks final, once nothing is left to review."""
    with refusals():
        return script_shape(marking.finalise(ctx, data.id))


@command("marking.exam.finalise", permission=MARK, audiences=MANAGE)
def exam_finalise(ctx: Context, data: One) -> dict[str, Any]:
    """Make every reviewed script of the exam final."""
    with refusals():
        return marking.finalise_all(ctx, data.id)


@dataclass
class Export:
    id: UUID
    short: bool = False  # only registration number, name, exam number and total


@query("marking.results.export", permission=MARK, audiences=MANAGE)
def results_export(ctx: Context, data: Export) -> dict[str, Any]:
    """The results as an Excel workbook, in base64."""
    with refusals():
        name, body = marking.export(ctx, data.id, data.short)
    return {"name": name, "content": b64encode(body).decode()}


@dataclass
class Removal:
    kind: str  # exam, candidate or script
    id: UUID


def _kind(data: Removal) -> str:
    return data.kind if data.kind in ("exam", "candidate") else "script"


@command("marking.remove", permission=MARK, audiences=MANAGE)
def remove(ctx: Context, data: Removal) -> dict[str, Any]:
    """To the bin for 7 days, then gone for good."""
    with refusals():
        marking.remove(ctx, _kind(data), data.id)
    return {"removed": True}


@command("marking.restore", permission=MARK, audiences=MANAGE)
def restore(ctx: Context, data: Removal) -> dict[str, Any]:
    with refusals():
        marking.restore(ctx, _kind(data), data.id)
    return {"restored": True}


@command("marking.forget", permission=MARK, audiences=MANAGE)
def forget(ctx: Context, data: Removal) -> dict[str, Any]:
    """Delete something in the bin for good, without waiting."""
    with refusals():
        marking.forget(ctx, _kind(data), data.id)
    return {"forgotten": True}


@query("marking.results", permission=MARK, audiences=MANAGE)
def results(ctx: Context, data: One) -> dict[str, Any]:
    """Marks per candidate once final or approved, each question's mean, who has no final script, and how many wait for review."""
    with refusals():
        return marking.results(ctx, data.id)


@dataclass
class Since:
    days: int = 30


@query("marking.activity", permission=OVERSEE, audiences=MANAGE)
def activity(ctx: Context, data: Since) -> dict[str, Any]:
    """How much marking each examiner did: exams, scripts and final ones. Never what the marks were."""
    days = max(1, min(int(data.days), 366))
    return {"items": store().scripts.counts(ctx.container.id, now() - timedelta(days=days))}


@query("marking.mine", permission=MARK, audiences=MANAGE)
def mine(ctx: Context, data: Nothing) -> dict[str, Any]:
    """How much you marked here: exams with scripts, scripts and final ones."""
    found = next((r for r in store().scripts.counts(ctx.container.id, None) if r["examiner"] == ctx.actor.id), {})
    return {k: found.get(k, 0) for k in ("exams", "scripts", "final")}


@dataclass
class Send:
    exam: UUID
    target: UUID  # such as a gradebook assessment
    to: str = "gradebook.assessment"
    match: str = "reg_number"  # candidates' registration numbers are students' numbers; or exam_number


@command("marking.send", permission=MARK, audiences=MANAGE)
def send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send final marks on, scaled to what it's out of; candidates who match no student are listed."""
    with refusals():
        return marking.send(ctx, data.exam, data.to, data.target, data.match)


OPERATIONS = [exam_list, exam_set, exam_show, candidate_add, candidate_update, candidate_remove,
              candidate_removed, reader_list,
              script_add, script_show, script_pages, script_mark, script_draft, script_decide, scheme_read,
              scheme_sort,
              exam_finalise, script_list, review, correct, finalise, remove, restore, forget, results, results_export,
              activity, mine, send]
