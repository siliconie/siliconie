"""Exams, candidates and scripts; what goes to review; settling it; making scripts final; the results; and the bin."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules, sheet
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, counted, destination, marker, now, reader, store

PURGE = "marking.purge"


def exam(ctx: Context, key: Any, *, removed: bool = False) -> e.Exam:
    """The examiner's own exam. Nobody else in the place sees it, admins included."""
    x = store().exams.get(as_uuid(key, "exam") or UUID(int=0))
    if x is None or x.container_id != ctx.container.id or x.examiner != ctx.actor.id or \
            (x.removed_at is not None) != removed:
        raise Refused("no_such_exam")
    return x


def set_exam(ctx: Context, key: Any, given: dict[str, Any]) -> e.Exam:
    if key is None:
        x, new = e.Exam(id=new_id(), container_id=ctx.container.id, examiner=ctx.actor.id, title="",
                        created_at=now()), True
    else:
        x, new = exam(ctx, key), False
    if new or "title" in given:
        x.title = rules.text(given.get("title"), "title", 160, needed=True)
    for k, limit in (("subject", 120), ("class_label", 120), ("reg_prefix", 32), ("reg_mask", 64)):
        if k in given:
            setattr(x, k, rules.text(given[k], k, limit))
    if "instructions" in given:
        x.instructions = str(given["instructions"] or "")[:6000]
    if "held_on" in given:
        from datetime import date

        try:
            x.held_on = date.fromisoformat(str(given["held_on"])) if given["held_on"] else None
        except ValueError:
            raise Rejected("held_on", "invalid") from None
    if new or "questions" in given:
        qs = rules.questions(given.get("questions"))
        if not new and store().scripts.of(x.id) and [q["no"] for q in qs] != [q["no"] for q in x.questions]:
            raise Refused("exam_has_scripts")
        x.questions = qs
    (store().exams.add if new else store().exams.save)(x)
    ctx.changed("marking.exam", resource=x.id)
    return x


def add_candidates(ctx: Context, key: Any, people: Any) -> list[e.Candidate]:
    x = exam(ctx, key)
    if not isinstance(people, list) or not people:
        raise Rejected("candidates", "invalid_candidates")
    have = {c.exam_number for c in store().candidates.of(x.id)}
    if len(have) + len(people) > e.MOST_CANDIDATES:
        raise Rejected("candidates", "invalid_candidates")
    made = []
    for p in people:
        if not isinstance(p, dict):
            raise Rejected("candidates", "invalid_candidates")
        number = str(p.get("exam_number") or "").strip()  # the school's own: kept exactly
        if not number or len(number) > 40 or number in have:
            raise Rejected("candidates", "candidate_number_taken" if number in have else "invalid_candidates")
        have.add(number)
        c = e.Candidate(id=new_id(), exam_id=x.id, exam_number=number,
                        name=rules.text(p.get("name"), "candidates", 160),
                        reg_number=rules.text(p.get("reg_number"), "candidates", 40))
        store().candidates.add(c)
        made.append(c)
    _match_again(ctx, x, {c.exam_number for c in made})
    ctx.changed("marking.exam", resource=x.id)
    return made


def _match_again(ctx: Context, x: e.Exam, numbers: set[str]) -> None:
    """Scripts that waited because nobody had their number: now somebody has."""
    for s in store().scripts.of(x.id):
        if s.candidate_id is None and s.exam_number in numbers:
            s = store().scripts.locked(s.id)
            _place(s, s.exam_number)
            if s.candidate_id is not None:
                s.review = [r for r in s.review if r["field"] != "exam_number"]
                _review(ctx, s)
                store().scripts.save(s)


def change_candidate(ctx: Context, key: Any, candidate: Any, given: dict[str, Any]) -> e.Candidate:
    """Correct a candidate's number, name or registration number. Their script goes with them."""
    x = exam(ctx, key)
    c = store().candidates.get(as_uuid(candidate, "candidate") or UUID(int=0))
    if c is None or c.exam_id != x.id:
        raise Refused("no_such_exam_candidate")
    if "exam_number" in given:
        number = str(given["exam_number"] or "").strip()
        if not number or len(number) > 40:
            raise Rejected("exam_number", "required" if not number else "too_long")
        other = store().candidates.by_number(x.id, number)
        if other is not None and other.id != c.id:
            raise Rejected("exam_number", "candidate_number_taken")
        c.exam_number = number
    for k, limit in (("name", 160), ("reg_number", 40)):
        if k in given:
            setattr(c, k, rules.text(given[k], k, limit))
    store().candidates.save(c)
    for s in store().scripts.of(x.id):
        if s.candidate_id == c.id and s.exam_number != c.exam_number:
            s = store().scripts.locked(s.id)
            s.exam_number = c.exam_number
            store().scripts.save(s)
    _match_again(ctx, x, {c.exam_number})
    ctx.changed("marking.exam", resource=x.id)
    return c


def remove_candidate(ctx: Context, key: Any, candidate: Any) -> None:
    x = exam(ctx, key)
    c = store().candidates.get(as_uuid(candidate, "candidate") or UUID(int=0))
    if c is None or c.exam_id != x.id:
        raise Refused("no_such_exam_candidate")
    if any(s.candidate_id == c.id for s in store().scripts.of(x.id)):
        raise Refused("candidate_has_a_script")
    store().candidates.delete(c.id)
    ctx.changed("marking.exam", resource=x.id)


def floor(ctx: Context) -> float:
    return float(ctx.settings("marking.sure_enough") or 90) / 100


def _review(ctx: Context, x: e.Script) -> None:
    """Work out what's doubtful again, keeping what people already settled."""
    settled = {r["field"]: r for r in x.review if r.get("value") is not None and r["field"] != "total"}
    known = x.candidate_id is not None
    found = rules.doubts(x.marks, x.total_read, x.total_confidence, known, x.exam_number_confidence, floor(ctx))
    x.review = [settled.get(f) or {"field": f, "reason": why, "value": None, "by": None, "at": None}
                for f, why in found if f not in settled] + list(settled.values())
    open_ = [r for r in x.review if r.get("value") is None]
    x.status = e.PENDING if open_ else e.REVIEWED


def _place(x: e.Script, number: str) -> None:
    x.exam_number = number
    c = store().candidates.by_number(x.exam_id, number) if number else None
    taken = c is not None and any(s.candidate_id == c.id and s.id != x.id for s in store().scripts.of(x.exam_id))
    x.candidate_id = c.id if c is not None and not taken else None


def add_script(ctx: Context, key: Any, given: dict[str, Any]) -> e.Script:
    x = exam(ctx, key)
    files = _pages(given.get("files") or ([given["file"]] if given.get("file") else []))
    file = files[0] if files else ""
    source = rules.text(given.get("reader"), "reader", 60) or e.HAND
    if source == e.HAND:
        read = {"exam_number": given.get("exam_number"), "marks": given.get("marks") or [],
                "total": given.get("total")}
    else:
        found = reader(source)
        if found is None:
            raise Rejected("reader", "no_such_reader")
        if not file:
            raise Rejected("file", "required")
        with counted(ctx):
            read = found.read(ctx, _told(x), file) or {}
    by_no = {}
    for m in read.get("marks") or []:
        if isinstance(m, dict) and str(m.get("no") or "") in {q["no"] for q in x.questions}:
            by_no[str(m["no"])] = m
    marks = []
    for q in x.questions:
        m = by_no.get(q["no"])
        value = None
        if m is not None and m.get("mark") not in (None, ""):
            try:
                value = rules.num(rules.amount(m.get("mark"), "marks"))
            except Rejected:
                value = None
        marks.append({"no": q["no"], "most": q["most"], "mark": value,
                      "confidence": rules.confidence(m.get("confidence")) if m and source != e.HAND else None,
                      "source": source})
    total = read.get("total")
    s = e.Script(id=new_id(), exam_id=x.id, container_id=x.container_id, marks=marks,
                 total_read=rules.num(rules.amount(total, "total")) if total not in (None, "") else None,
                 total_confidence=rules.confidence(read.get("total_confidence")) if source != e.HAND else None,
                 exam_number_confidence=rules.confidence(read.get("exam_number_confidence"))
                 if source != e.HAND else None,
                 source=source, file=file, files=files, added_by=ctx.actor.id, created_at=now())
    _place(s, str(read.get("exam_number") or "").strip()[:40])
    _review(ctx, s)
    store().scripts.add(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def _told(x: e.Exam) -> dict[str, Any]:
    return {"id": str(x.id), "title": x.title, "questions": x.questions, "instructions": x.instructions}


def _pages(given: Any) -> list[str]:
    if not isinstance(given, list):
        raise Rejected("files", "invalid")
    if len(given) > e.MOST_PAGES:
        raise Rejected("files", "too_many_pages")
    return [rules.text(f, "files", 80, needed=True) for f in given]


def set_pages(ctx: Context, key: Any, files: Any) -> e.Script:
    """A script's pages, in order: all of them, in place of what it had."""
    _x, s = script(ctx, key, lock=True)
    if s.status == e.FINAL:
        raise Refused("script_is_final")
    s.files = _pages(files)
    s.file = s.files[0] if s.files else ""
    store().scripts.save(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def propose(ctx: Context, key: Any, by: str) -> e.Script:
    """Have a marker mark the written answers. Its marks are kept beside the script's own until a person decides."""
    x, s = script(ctx, key)
    if s.status == e.FINAL:
        raise Refused("script_is_final")
    if s.candidate_id is None:
        raise Refused("script_has_no_candidate")
    if not s.files:
        raise Refused("script_has_no_pages")
    found = marker(by)
    if found is None:
        raise Rejected("marker", "no_such_marker")
    with counted(ctx):
        marks = rules.proposed(x.questions, found.mark(ctx, _told(x), s.files))
        x, s = script(ctx, key, lock=True)  # it took a while: what people did meanwhile stays
        if s.status == e.FINAL:
            raise Refused("script_is_final")
        s.proposal = {"by": by, "at": now().isoformat(), "marks": marks}
        store().scripts.save(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def draft(ctx: Context, key: Any, marks: Any) -> e.Script:
    """The examiner's own marks and comments, kept beside the script's own until they approve them. They go onto what
    a marker proposed; without that, onto a fresh sheet that starts from the marks the script has."""
    _x, s = script(ctx, key, lock=True)
    if s.status == e.FINAL:
        raise Refused("script_is_final")
    if not s.proposal:
        s.proposal = {"by": e.HAND, "at": now().isoformat(), "marks": [
            {"no": m["no"], "most": m["most"], "mark": m["mark"], "answer": "", "why": m.get("why") or "",
             "confidence": None} for m in s.marks]}
    rows = {p["no"]: p for p in s.proposal["marks"]}
    if not isinstance(marks or [], list):
        raise Rejected("marks", "invalid")
    for given in marks or []:
        p = rows.get(str(given.get("no") or "")) if isinstance(given, dict) else None
        if p is None:
            raise Rejected("marks", "no_such_exam_question")
        if "mark" in given:
            value = None if given["mark"] in (None, "") else rules.amount(given["mark"], "marks")
            if value is not None and value > Decimal(p["most"]):
                raise Rejected("marks", "more_than_the_question")
            value = None if value is None else rules.num(value)
            if value != p["mark"]:
                p.update(mark=value, confidence=None, own=True)
        if "why" in given:
            p["why"] = str(given["why"] or "").strip()[:1000]
    s.proposal = {**s.proposal}
    store().scripts.save(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def decide(ctx: Context, key: Any, approve: bool, marks: Any) -> e.Script:
    """Approve the proposed marks, with the person's own where they differ, or drop them."""
    _x, s = script(ctx, key, lock=True)
    if s.status == e.FINAL:
        raise Refused("script_is_final")
    if not s.proposal:
        raise Refused("nothing_proposed")
    if approve:
        own = {str(k): v for k, v in (marks or {}).items()}
        if set(own) - {p["no"] for p in s.proposal["marks"]}:
            raise Rejected("marks", "no_such_exam_question")
        at, settled = now().isoformat(), []
        for p in s.proposal["marks"]:
            value = own.get(p["no"], p["mark"])
            if value in (None, ""):
                raise Rejected("marks", "mark_every_question")
            mark = rules.amount(value, "marks")
            if mark > Decimal(p["most"]):
                raise Rejected("marks", "more_than_the_question")
            m = next(m for m in s.marks if m["no"] == p["no"])
            as_proposed = p["mark"] is not None and mark == Decimal(p["mark"]) and not p.get("own")
            m.update(mark=rules.num(mark), confidence=None, source=s.proposal["by"] if as_proposed else e.HAND,
                     why=p["why"])
            settled.append({"field": f"question:{p['no']}", "reason": "approved", "value": m["mark"],
                            "by": str(ctx.actor.id), "at": at})
        s.review = [r for r in s.review if not r["field"].startswith("question:") and r["field"] != "total"] + settled
        s.total_read, s.total_confidence = None, None  # a total written by another marker no longer applies
        _review(ctx, s)
    s.proposal = {}
    store().scripts.save(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def read_scheme(ctx: Context, key: Any, by: str, files: Any, given: str) -> dict[str, Any]:
    """Read a marking scheme into the exam's questions, to look through and save. Nothing is changed."""
    x = exam(ctx, key)
    found = marker(by)
    if found is None:
        raise Rejected("marker", "no_such_marker")
    files, given = _pages(files or []), str(given or "")[:50_000]
    if not files and not given.strip():
        raise Rejected("files", "required")
    with counted(ctx):
        got = found.scheme(ctx, x.questions, files, given) or {}
    read = {str(q.get("no") or "").strip(): q for q in got.get("questions") or [] if isinstance(q, dict)}
    out = []
    for q in x.questions:  # the exam's questions and their marks stay the teacher's
        new = {k: v for k, v in (read.get(q["no"]) or {}).items()
               if k in ("question", "answer", "guidance", "criteria") and v}
        try:
            out += rules.questions([{**q, **new}])
        except Rejected:
            out.append(q)
    return {"instructions": str(got.get("instructions") or x.instructions)[:6000], "questions": out,
            "found": [q["no"] for q in x.questions if q["no"] in read]}


def script(ctx: Context, key: Any, *, lock: bool = False, removed: bool = False) -> tuple[e.Exam, e.Script]:
    k = as_uuid(key, "script") or UUID(int=0)
    s = store().scripts.locked(k) if lock else store().scripts.get(k)
    if s is None or (s.removed_at is not None) != removed:
        raise Refused("no_such_script")
    x = exam(ctx, s.exam_id)
    return x, s


def correct(ctx: Context, key: Any, field: str, value: Any) -> e.Script:
    """A person settles one thing: the exam number, a question's mark, or the total."""
    x, s = script(ctx, key, lock=True)
    if s.status == e.FINAL:
        raise Refused("script_is_final")
    if field == "exam_number":
        number = str(value or "").strip()
        _place(s, number)
        if s.candidate_id is None:
            raise Rejected("value", "no_such_candidate_number")
        settled = number
    elif field.startswith("question:"):
        no = field.split(":", 1)[1]
        m = next((m for m in s.marks if m["no"] == no), None)
        if m is None:
            raise Rejected("field", "no_such_exam_question")
        mark = rules.amount(value, "value")
        if mark > Decimal(m["most"]):
            raise Rejected("value", "more_than_the_question")
        m.update(mark=rules.num(mark), confidence=None, source=e.HAND)
        settled = m["mark"]
    elif field == "total":
        s.total_read = rules.num(rules.amount(value, "value")) if value not in (None, "") else None
        settled = s.total_read or ""
    else:
        raise Rejected("field", "no_such_exam_question")
    s.review = [r for r in s.review if r["field"] != field]
    _review(ctx, s)
    still = any(r["field"] == field and r.get("value") is None for r in s.review)
    if not still and field != "total":  # the total is always checked again against the marks
        s.review.append({"field": field, "reason": "settled", "value": settled, "by": str(ctx.actor.id),
                         "at": now().isoformat()})
        _review(ctx, s)
    store().scripts.save(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def finalise(ctx: Context, key: Any) -> e.Script:
    x, s = script(ctx, key, lock=True)
    if s.status == e.FINAL:
        return s
    if s.status != e.REVIEWED:
        raise Refused("script_needs_review")
    s.status = e.FINAL
    store().scripts.save(s)
    ctx.changed("marking.script", resource=s.id)
    return s


def finalise_all(ctx: Context, key: Any) -> dict[str, int]:
    """Make every reviewed script of an exam final; those still waiting are left and counted."""
    x = exam(ctx, key)
    found = store().scripts.of(x.id)
    done = [s for s in found if s.status == e.REVIEWED]
    for s in done:
        finalise(ctx, s.id)
    return {"final": len(done), "waiting": sum(1 for s in found if s.status == e.PENDING)}


def total(s: e.Script) -> Decimal:
    return sum((Decimal(m["mark"]) for m in s.marks if m["mark"] is not None), Decimal("0"))


def results(ctx: Context, key: Any) -> dict[str, Any]:
    x = exam(ctx, key)
    scripts = [s for s in store().scripts.of(x.id) if s.status == e.FINAL]
    people = {c.id: c for c in store().candidates.of(x.id)}
    most = sum((Decimal(q["most"]) for q in x.questions), Decimal("0"))
    rows = []
    for s in scripts:
        c = people.get(s.candidate_id)
        t = total(s)
        rows.append({"exam_number": c.exam_number if c else s.exam_number, "name": c.name if c else "",
                     "reg_number": c.reg_number if c else "", "total": rules.num(t),
                     "percent": str((t * 100 / most).quantize(Decimal("0.1"))) if most else "0.0",
                     "marks": {m["no"]: m["mark"] for m in s.marks}})
    rows.sort(key=lambda r: r["exam_number"])
    means = {}
    for q in x.questions:
        got = [Decimal(m["mark"]) for s in scripts for m in s.marks if m["no"] == q["no"] and m["mark"] is not None]
        means[q["no"]] = str((sum(got) / len(got)).quantize(Decimal("0.01"))) if got else None
    done = {s.candidate_id for s in scripts}
    return {"exam": x.id, "out_of": rules.num(most), "rows": rows, "question_means": means,
            "missing": sorted(c.exam_number for c in people.values() if c.id not in done),
            "waiting_review": sum(1 for s in store().scripts.of(x.id) if s.status == e.PENDING)}


def export(ctx: Context, key: Any) -> tuple[str, bytes]:
    """The final results as an Excel workbook: its name and its bytes."""
    x, r = exam(ctx, key), results(ctx, key)
    nos = [q["no"] for q in x.questions]
    rows: list[list[Any]] = [["Examination number", "Registration number", "Candidate name",
                              *[f"Q{no}" for no in nos], f"Total (out of {r['out_of']})", "Percent"]]
    for row in r["rows"]:
        marks = [row["marks"].get(no) for no in nos]
        rows.append([row["exam_number"], row["reg_number"], row["name"],
                     *[Decimal(m) if m is not None else None for m in marks], Decimal(row["total"]),
                     Decimal(row["percent"])])
    name = "".join(c if c.isalnum() or c in " -_" else " " for c in x.title).strip() or "Results"
    return f"{' '.join(name.split())}.xlsx", sheet.workbook(x.title, rows)


def remove(ctx: Context, kind: str, key: Any) -> None:
    """To the bin for 7 days; then gone for good."""
    if kind == "exam":
        x = exam(ctx, key)
        x.removed_at = now()
        store().exams.save(x)
        ident = x.id
    else:
        x, s = script(ctx, key, lock=True)
        s.removed_at = now()
        store().scripts.save(s)
        ident = s.id
    jobs.schedule(PURGE, {"kind": kind, "id": str(ident)}, container=ctx.container.id,
                  at=now() + timedelta(days=e.TRASH_DAYS), key=f"{PURGE}:{ident}")
    ctx.changed(f"marking.{kind}", resource=ident)


def restore(ctx: Context, kind: str, key: Any) -> None:
    if kind == "exam":
        x = exam(ctx, key, removed=True)
        x.removed_at = None
        store().exams.save(x)
        ident = x.id
    else:
        x, s = script(ctx, key, lock=True, removed=True)
        s.removed_at = None
        store().scripts.save(s)
        ident = s.id
    ctx.changed(f"marking.{kind}", resource=ident)


def forget(ctx: Context, kind: str, key: Any) -> None:
    """Take something out of the bin for good, now."""
    found = exam(ctx, key, removed=True) if kind == "exam" else script(ctx, key, removed=True)[1]
    _erase(kind, found.id)
    ctx.changed(f"marking.{kind}", resource=found.id)


def _erase(kind: str, key: UUID) -> None:
    if kind == "exam":
        for s in store().scripts.of(key) + store().scripts.of(key, removed=True):
            store().scripts.delete(s.id)
        for c in store().candidates.of(key):
            store().candidates.delete(c.id)
        store().exams.delete(key)
    else:
        store().scripts.delete(key)


def purge(kind: str, key: UUID) -> str:
    if kind == "exam":
        x = store().exams.get(key)
        if x is None or x.removed_at is None or now() - x.removed_at < timedelta(days=e.TRASH_DAYS):
            return "kept"
        _erase(kind, x.id)
        return "purged"
    s = store().scripts.get(key)
    if s is None or s.removed_at is None or now() - s.removed_at < timedelta(days=e.TRASH_DAYS):
        return "kept"
    _erase(kind, s.id)
    return "purged"


def send(ctx: Context, key: Any, to: str, target: Any, match: str) -> dict[str, Any]:
    """Send each final script's total, scaled to what the destination is out of, to the student whose number matches
    the candidate's registration number (or exam number). Candidates who match nobody are listed, not guessed."""
    x = exam(ctx, key)
    found = destination(to)
    if found is None:
        raise Rejected("to", "no_such_marks_destination")
    target_id = as_uuid(target, "target")
    there = found.describe(ctx.container.id, target_id) if target_id else None
    if there is None:
        raise Rejected("target", "no_such_marks_destination")
    if match not in ("reg_number", "exam_number"):
        raise Rejected("match", "invalid_candidate_match")
    by_number = {str(s["number"]).strip(): s["id"] for s in there["students"]}
    people = {c.id: c for c in store().candidates.of(x.id)}
    most = sum((Decimal(q["most"]) for q in x.questions), Decimal("0"))
    out_of = Decimal(str(there["out_of"]))
    rows, unmatched = [], []
    for s in store().scripts.of(x.id):
        if s.status != e.FINAL or s.candidate_id not in people:
            continue
        c = people[s.candidate_id]
        student = by_number.get((c.reg_number if match == "reg_number" else c.exam_number).strip())
        if student is None:
            unmatched.append(c.exam_number)
            continue
        rows.append({"student": str(student), "marks": str((total(s) * out_of / most).quantize(Decimal("0.01")))})
    if rows:
        found.send(ctx, target_id, rows)
    return {"sent": len(rows), "unmatched": sorted(unmatched), "to": there["label"]}
