"""Recording assays, withdrawing them, checking them, and the latest results for something."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Checked, Recorded
from .ports import as_uuid, now, store, subject


def assay(ctx: Context, key: Any, *, lock: bool = False) -> e.Assay:
    k = as_uuid(key, "assay") or UUID(int=0)
    x = store().assays.locked(k) if lock else store().assays.get(k)
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_assay")
    return x


def record(ctx: Context, given: dict[str, Any]) -> e.Assay:
    kind = rules.text(given.get("subject_type"), "subject_type", 60)
    key = as_uuid(given.get("subject"), "subject")
    if kind:
        found = subject(kind)
        if found is None:
            raise Rejected("subject_type", "no_such_assay_subject")
        label = found.describe(ctx.container.id, key) if key else None
        if label is None:
            raise Rejected("subject", "no_such_assay_subject")
    else:
        key, label = None, rules.text(given.get("subject_label"), "subject_label", 160, needed=True)
    source = given.get("source") or e.DECLARED
    if source not in e.SOURCES:
        raise Rejected("source", "invalid_assay_source")
    lab = rules.text(given.get("lab_name"), "lab_name", 160)
    report = rules.text(given.get("report_file"), "report_file", 80)
    if source == e.LAB and not (lab and report):
        raise Rejected("report_file", "lab_needs_a_report")
    sampled, reported = rules.day(given.get("sampled_on"), "sampled_on"), rules.day(given.get("reported_on"),
                                                                                    "reported_on")
    if sampled and reported and reported < sampled:
        raise Rejected("reported_on", "reported_before_sampled")
    x = e.Assay(id=new_id(), container_id=ctx.container.id, subject_type=kind, subject_id=key, subject_label=label,
                source=source, results=rules.results(given.get("results"), e.MOST_RESULTS), lab_name=lab,
                sample_ref=rules.text(given.get("sample_ref"), "sample_ref", 80), sampled_on=sampled,
                reported_on=reported, report_file=report, notes=str(given.get("notes") or "")[:2000].strip(),
                recorded_by=ctx.actor.id, created_at=now())
    store().assays.add(x)
    if kind and key:
        subject(kind).recorded(ctx, key, {"id": str(x.id), "source": x.source, "lab": x.lab_name,
                                          "results": x.results})
    ctx.emit(Recorded(assay=x.id, container=x.container_id, subject_type=kind, subject=key, source=source))
    ctx.changed("assays.assay", resource=x.id)
    return x


def withdraw(ctx: Context, key: Any, reason: str) -> e.Assay:
    x = assay(ctx, key, lock=True)
    if x.status == e.WITHDRAWN:
        return x
    x.status, x.withdrawn_reason = e.WITHDRAWN, rules.text(reason, "reason", 300, needed=True)
    store().assays.save(x)
    ctx.changed("assays.assay", resource=x.id)
    return x


def check(ctx: Context, key: Any, note: str) -> e.Assay:
    """Someone other than whoever recorded it says it holds: against the lab's report, or a sample of their own."""
    x = assay(ctx, key, lock=True)
    if x.status != e.RECORDED:
        raise Refused("assay_withdrawn")
    if x.recorded_by == ctx.actor.id:
        raise Refused("not_your_own_assay_to_check")
    if x.checked_by is None:
        x.checked_by, x.checked_at, x.check_note = ctx.actor.id, now(), rules.text(note, "note", 500)
        store().assays.save(x)
        ctx.emit(Checked(assay=x.id, container=x.container_id, recorded_by=x.recorded_by,
                         subject_label=x.subject_label))
        ctx.changed("assays.assay", resource=x.id)
    return x


def latest(place: UUID, kind: str, key: UUID) -> list[dict[str, Any]]:
    """Each result's newest value across the assays still standing, checked ones first among the same day."""
    found = [x for x in store().assays.of(place, subject_type=kind, subject=key) if x.status == e.RECORDED]
    found.sort(key=lambda x: (x.reported_on or x.sampled_on or x.created_at.date(), x.checked_by is not None,
                              x.created_at), reverse=True)
    out: dict[str, dict[str, Any]] = {}
    for x in found:
        for r in x.results:
            out.setdefault(r["name"].lower(), {**r, "assay": x.id, "source": x.source,
                                               "checked": x.checked_by is not None})
    return list(out.values())
