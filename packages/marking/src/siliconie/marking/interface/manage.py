"""Marking (``manage``): an examiner's own exams, candidates and scripts, the review queue, final marks and results;
and, for whoever oversees, how much marking was done (never the marks)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import marking
from ..application.ports import now, readers, refusals, store
from ..domain import entities as e

MANAGE = ["manage"]
MARK, OVERSEE = "marking.mark", "marking.oversee"
PERMISSIONS = [MARK, OVERSEE]


def exam_shape(x: e.Exam) -> dict[str, Any]:
    return {"id": x.id, "title": x.title, "subject": x.subject, "class_label": x.class_label, "held_on": x.held_on,
            "questions": x.questions, "created_at": x.created_at, "removed_at": x.removed_at}


def script_shape(s: e.Script) -> dict[str, Any]:
    return {"id": s.id, "exam": s.exam_id, "candidate": s.candidate_id, "exam_number": s.exam_number,
            "exam_number_confidence": s.exam_number_confidence, "marks": s.marks,
            "total": str(marking.total(s)), "total_read": s.total_read, "total_confidence": s.total_confidence,
            "review": s.review, "open": [r for r in s.review if r.get("value") is None], "status": s.status,
            "source": s.source, "file": s.file, "created_at": s.created_at, "removed_at": s.removed_at}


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
    questions: list[dict[str, Any]] | None = None  # [{"no", "most", "criteria": [{"text", "marks"}], "answer"}]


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


@command("marking.candidate.add", permission=MARK, audiences=MANAGE)
def candidate_add(ctx: Context, data: Candidates) -> dict[str, Any]:
    with refusals():
        return {"added": len(marking.add_candidates(ctx, data.exam, data.candidates))}


@dataclass
class Candidate:
    exam: UUID
    candidate: UUID


@command("marking.candidate.remove", permission=MARK, audiences=MANAGE)
def candidate_remove(ctx: Context, data: Candidate) -> dict[str, Any]:
    with refusals():
        marking.remove_candidate(ctx, data.exam, data.candidate)
    return {"removed": True}


@dataclass
class Nothing:
    pass


@query("marking.readers", permission=MARK, audiences=MANAGE)
def reader_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """What can read scanned scripts here, besides typing marks by hand."""
    return {"items": [{"key": r.key, "label": str(r.label)} for r in readers()]}


@dataclass
class AddScript:
    exam: UUID
    reader: str = ""  # empty: typed by hand
    file: str = ""  # the scan, for a reader
    exam_number: str = ""
    marks: list[dict[str, Any]] | None = None  # [{"no", "mark"}], by hand
    total: str | None = None  # the total written on the script, to check against


@command("marking.script.add", permission=MARK, audiences=MANAGE)
def script_add(ctx: Context, data: AddScript) -> dict[str, Any]:
    """Add a script: anything doubtful goes to review."""
    with refusals():
        return script_shape(marking.add_script(ctx, data.exam, vars(data)))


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


@dataclass
class Removal:
    kind: str  # exam or script
    id: UUID


@command("marking.remove", permission=MARK, audiences=MANAGE)
def remove(ctx: Context, data: Removal) -> dict[str, Any]:
    """To the bin for 7 days, then gone for good."""
    with refusals():
        marking.remove(ctx, "exam" if data.kind == "exam" else "script", data.id)
    return {"removed": True}


@command("marking.restore", permission=MARK, audiences=MANAGE)
def restore(ctx: Context, data: Removal) -> dict[str, Any]:
    with refusals():
        marking.restore(ctx, "exam" if data.kind == "exam" else "script", data.id)
    return {"restored": True}


@query("marking.results", permission=MARK, audiences=MANAGE)
def results(ctx: Context, data: One) -> dict[str, Any]:
    """Final marks per candidate, each question's mean, who has no final script, and how many wait for review."""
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


OPERATIONS = [exam_list, exam_set, exam_show, candidate_add, candidate_remove, reader_list, script_add,
              script_list, review, correct, finalise, remove, restore, results, activity, send]
