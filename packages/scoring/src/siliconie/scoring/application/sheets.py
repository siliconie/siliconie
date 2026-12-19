"""Writing a sheet, opening it, and closing it with its result. ``owner`` is the subject type of the package that
calls, or empty for the place's staff: each changes only its own sheets. Every change holds the sheet."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import SheetFinished, SheetOpened
from .ports import as_uuid, now, store


def get(ctx: Context, sheet_id: Any, *, lock: bool = False) -> e.Sheet:
    sheets = store().sheets
    key = as_uuid(sheet_id, "no_such_scoring_sheet")
    found = sheets.locked(key) if lock else sheets.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_scoring_sheet")
    return found


def _mine(ctx: Context, sheet_id: Any, owner: str, *statuses: str) -> e.Sheet:
    sheet = get(ctx, sheet_id, lock=True)
    if sheet.subject_type != owner:
        raise Refused("scoring_owned_elsewhere")
    if sheet.status not in statuses:
        raise Refused({e.DRAFT: "scoring_not_open", e.OPEN: "scoring_open"}.get(sheet.status, "scoring_finished"))
    return sheet


def parts(sheet: e.Sheet) -> tuple[list[e.Entry], list[e.Scorer]]:
    return store().entries.of(sheet.id), store().scorers.of(sheet.id)


def listed(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Sheet]:
    return store().sheets.page(ctx.container.id, status, after, limit)


# -- the sheet ------------------------------------------------------------------------------------------------------
def create(ctx: Context, given: dict[str, Any], *, owner: str = "", subject_id: Any = "") -> e.Sheet:
    sheet = e.Sheet(id=new_id(), container_id=ctx.container.id, title="",
                    subject_type=rules.text(owner, "subject_type", 100),
                    subject_id=rules.text(subject_id, "subject_id", 100, required=bool(owner)),
                    created_by=ctx.actor.id, created_at=now())
    _details(sheet, {"title": "", **given})
    store().sheets.add(sheet)
    return sheet


def change(ctx: Context, sheet_id: Any, given: dict[str, Any], *, owner: str = "") -> e.Sheet:
    """Only a draft: people score what was agreed before. Values of criteria taken out go too."""
    sheet = _mine(ctx, sheet_id, owner, e.DRAFT)
    _details(sheet, given)
    store().sheets.save(sheet)
    measured = {c.key for c in sheet.measured}
    for entry in store().entries.of(sheet.id):
        if set(entry.values) - measured:
            entry.values = {k: v for k, v in entry.values.items() if k in measured}
            store().entries.save(entry)
    return sheet


def _details(sheet: e.Sheet, given: dict[str, Any]) -> None:
    if "title" in given:
        sheet.title = rules.text(given["title"], "title", 200, required=True)
    if "criteria" in given:
        sheet.criteria = rules.criteria(given["criteria"])
    if "needed" in given:
        needed = given["needed"]
        if isinstance(needed, bool) or not isinstance(needed, int) or not 1 <= needed <= e.MAX_SCORERS:
            raise Rejected("needed", "out_of_range")
        sheet.needed = needed
    if "pass_mark" in given:
        sheet.pass_mark = None if given["pass_mark"] in (None, "") else rules.number(
            given["pass_mark"], "pass_mark", "invalid_scoring_percent", most=rules.HUNDRED)
    if "tie_break" in given:
        sheet.tie_break = rules.text(given["tie_break"], "tie_break", 40)
    rules.check_tie_break(sheet)


def remove(ctx: Context, sheet_id: Any, *, owner: str = "") -> None:
    store().sheets.remove(_mine(ctx, sheet_id, owner, e.DRAFT).id)


def open_(ctx: Context, sheet_id: Any, *, owner: str = "") -> e.Sheet:
    sheet = _mine(ctx, sheet_id, owner, e.DRAFT)
    entries, scorers = parts(sheet)
    rules.may_open(sheet, entries, scorers)
    sheet.status, sheet.opened_at = e.OPEN, now()
    store().sheets.save(sheet)
    ctx.emit(SheetOpened(sheet=sheet.id, container=sheet.container_id, subject_type=sheet.subject_type,
                         subject_id=sheet.subject_id, scorers=[s.person_id for s in scorers if s.counts]))
    return sheet


def close(ctx: Context, sheet_id: Any, *, owner: str = "") -> e.Sheet:
    """Work out the result and keep it. Nothing changes after."""
    sheet = _mine(ctx, sheet_id, owner, e.OPEN)
    entries, scorers = parts(sheet)
    rules.may_close(sheet, entries, scorers)
    sheet.results = [{**{k: v for k, v in r.items() if k != "entry"}, "entry": str(r["entry"].id)}
                     for r in rules.result(sheet, entries, scorers)]
    return get(ctx, _finish(ctx, sheet, e.CLOSED).id)  # as it is kept, the same as when it is read later


def cancel(ctx: Context, sheet_id: Any, reason: str, *, owner: str = "") -> e.Sheet:
    """Stop an open one without a result. What was scored stays sealed."""
    sheet = _mine(ctx, sheet_id, owner, e.OPEN)
    sheet.reason = rules.text(reason, "reason", 1000, required=True)
    return _finish(ctx, sheet, e.CANCELLED)


def _finish(ctx: Context, sheet: e.Sheet, status: str) -> e.Sheet:
    sheet.status, sheet.finished_at = status, now()
    store().sheets.save(sheet)
    ctx.emit(SheetFinished(sheet=sheet.id, container=sheet.container_id, subject_type=sheet.subject_type,
                           subject_id=sheet.subject_id, status=status))
    return sheet


# -- entries --------------------------------------------------------------------------------------------------------
def _entry(sheet: e.Sheet, entry_id: Any) -> e.Entry:
    key = as_uuid(entry_id, "no_such_scoring_entry")
    for x in store().entries.of(sheet.id):
        if x.id == key:
            return x
    raise Refused("no_such_scoring_entry")


def add_entry(ctx: Context, sheet_id: Any, label: str, values: dict[str, Any] | None = None, *,
              subject_id: Any = "", owner: str = "") -> e.Entry:
    sheet = _mine(ctx, sheet_id, owner, e.DRAFT)
    have = store().entries.of(sheet.id)
    if len(have) >= e.MAX_ENTRIES:
        raise Rejected("label", "too_many")
    entry = e.Entry(id=new_id(), sheet_id=sheet.id, label=rules.text(label, "label", 200, required=True),
                    subject_id=rules.text(subject_id, "subject_id", 100), values=rules.values(sheet, values or {}),
                    position=max((x.position + 1 for x in have), default=0))
    store().entries.add(entry)
    return entry


def change_entry(ctx: Context, sheet_id: Any, entry_id: Any, label: str | None = None,
                 values: dict[str, Any] | None = None, *, owner: str = "") -> e.Entry:
    """Its name while a draft; its measured values until the sheet closes, as when prices are opened last."""
    sheet = _mine(ctx, sheet_id, owner, e.DRAFT, *([e.OPEN] if label is None else []))
    entry = _entry(sheet, entry_id)
    if label is not None:
        entry.label = rules.text(label, "label", 200, required=True)
    if values is not None:
        entry.values = {**entry.values, **rules.values(sheet, values)}
    store().entries.save(entry)
    return entry


def remove_entry(ctx: Context, sheet_id: Any, entry_id: Any, *, owner: str = "") -> None:
    store().entries.remove(_entry(_mine(ctx, sheet_id, owner, e.DRAFT), entry_id).id)


def exclude_entry(ctx: Context, sheet_id: Any, entry_id: Any, reason: str, *, owner: str = "") -> e.Entry:
    """Take one out of an open sheet, saying why. It is never ranked, and stays listed."""
    entry = _entry(_mine(ctx, sheet_id, owner, e.OPEN), entry_id)
    if entry.excluded:
        raise Refused("scoring_entry_out")
    entry.excluded = rules.text(reason, "reason", 1000, required=True)
    store().entries.save(entry)
    return entry


# -- scorers --------------------------------------------------------------------------------------------------------
def add_scorer(ctx: Context, sheet_id: Any, person: UUID, *, owner: str = "") -> e.Scorer:
    """Name someone to score. Someone who stepped aside or was taken off does not come back."""
    sheet = _mine(ctx, sheet_id, owner, e.DRAFT, e.OPEN)
    have = store().scorers.of(sheet.id)
    if any(s.person_id == person for s in have):
        raise Refused("scoring_already_scorer")
    if len(have) >= e.MAX_SCORERS:
        raise Rejected("person", "too_many")
    scorer = e.Scorer(id=new_id(), sheet_id=sheet.id, container_id=sheet.container_id, person_id=person)
    store().scorers.add(scorer)
    return scorer


def remove_scorer(ctx: Context, sheet_id: Any, person: UUID, reason: str, *, owner: str = "") -> e.Scorer:
    """Their scores stay kept and no longer count. Nobody has seen them, so this cannot be used to pick a result."""
    sheet = _mine(ctx, sheet_id, owner, e.DRAFT, e.OPEN)
    scorer = next((s for s in store().scorers.of(sheet.id) if s.person_id == person and s.counts), None)
    if scorer is None:
        raise Refused("no_such_scorer")
    scorer.status, scorer.reason = e.REMOVED, rules.text(reason, "reason", 1000, required=True)
    store().scorers.save(scorer)
    return scorer
