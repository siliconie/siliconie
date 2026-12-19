"""Scoring for a place's staff (``manage``): writing sheets, naming scorers, and scoring."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import mine, sheets
from ..application.ports import refusals
from ..domain import entities as e
from . import shapes

MANAGE = ["manage"]
READ, WRITE, SCORE = "scoring.read", "scoring.manage", "scoring.score"
PERMISSIONS = [READ, WRITE, SCORE]


def full(sheet: e.Sheet) -> dict[str, Any]:
    return shapes.full(sheet, *sheets.parts(sheet))


def _again(ctx: Context, sheet_id: UUID) -> dict[str, Any]:
    return full(sheets.get(ctx, sheet_id))


@dataclass
class One:
    id: UUID


# -- sheets ---------------------------------------------------------------------------------------------------------
@dataclass
class Filter(Page):
    status: str = ""  # draft, open, closed or cancelled; empty for all


@query("scoring.sheet.list", permission=READ, audiences=MANAGE)
def sheet_list(ctx: Context, data: Filter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: sheets.listed(ctx, data.status, after, limit), data, shapes.sheet)


@query("scoring.sheet.show", permission=READ, audiences=MANAGE)
def sheet_show(ctx: Context, data: One) -> dict[str, Any]:
    """A sheet and how far each scorer is. Scores and results show once it is closed."""
    with refusals():
        return _again(ctx, data.id)


@dataclass
class CreateSheet:
    title: str
    criteria: list[Any] = field(default_factory=list)  # {"key", "title", "weight", "kind", "guide", "max", "pass_mark"}
    needed: int = 1  # how many people must score
    pass_mark: str = ""  # the least percentage of the scored weights
    tie_break: str = ""  # a criterion's key; empty to let equal totals share a rank


@command("scoring.sheet.create", permission=WRITE, audiences=MANAGE)
def sheet_create(ctx: Context, data: CreateSheet) -> dict[str, Any]:
    """A criterion's ``kind`` is scored (by people, out of ``max``), lowest or highest (a measured value)."""
    with refusals():
        return full(sheets.create(ctx, {k: getattr(data, k) for k in DETAILS}))


DETAILS = ("title", "criteria", "needed", "pass_mark", "tie_break")


@dataclass
class UpdateSheet:
    id: UUID
    title: str | None = None
    criteria: list[Any] | None = None
    needed: int | None = None
    pass_mark: str | None = None  # empty text clears it
    tie_break: str | None = None


@command("scoring.sheet.update", permission=WRITE, audiences=MANAGE)
def sheet_update(ctx: Context, data: UpdateSheet) -> dict[str, Any]:
    """Change a draft."""
    with refusals():
        return full(sheets.change(ctx, data.id, {k: v for k in DETAILS if (v := getattr(data, k)) is not None}))


@command("scoring.sheet.remove", permission=WRITE, audiences=MANAGE)
def sheet_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete a draft."""
    with refusals():
        sheets.remove(ctx, data.id)
    return {"removed": True}


@command("scoring.sheet.open", permission=WRITE, audiences=MANAGE)
def sheet_open(ctx: Context, data: One) -> dict[str, Any]:
    """Let the scorers start. The criteria and the entries are fixed from here."""
    with refusals():
        return full(sheets.open_(ctx, data.id))


@command("scoring.sheet.close", permission=WRITE, audiences=MANAGE)
def sheet_close(ctx: Context, data: One) -> dict[str, Any]:
    """Work out the result, once every score is in. Nothing changes after."""
    with refusals():
        return full(sheets.close(ctx, data.id))


@dataclass
class Cancel:
    id: UUID
    reason: str


@command("scoring.sheet.cancel", permission=WRITE, audiences=MANAGE)
def sheet_cancel(ctx: Context, data: Cancel) -> dict[str, Any]:
    with refusals():
        return full(sheets.cancel(ctx, data.id, data.reason))


# -- entries --------------------------------------------------------------------------------------------------------
@dataclass
class AddEntry:
    sheet: UUID
    label: str
    values: dict[str, Any] = field(default_factory=dict)  # a measured criterion's key -> its value


@command("scoring.entry.add", permission=WRITE, audiences=MANAGE)
def entry_add(ctx: Context, data: AddEntry) -> dict[str, Any]:
    with refusals():
        sheets.add_entry(ctx, data.sheet, data.label, data.values)
        return _again(ctx, data.sheet)


@dataclass
class UpdateEntry:
    sheet: UUID
    id: UUID
    label: str | None = None  # while a draft
    values: dict[str, Any] | None = None  # until it closes


@command("scoring.entry.update", permission=WRITE, audiences=MANAGE)
def entry_update(ctx: Context, data: UpdateEntry) -> dict[str, Any]:
    with refusals():
        sheets.change_entry(ctx, data.sheet, data.id, data.label, data.values)
        return _again(ctx, data.sheet)


@dataclass
class OneEntry:
    sheet: UUID
    id: UUID


@command("scoring.entry.remove", permission=WRITE, audiences=MANAGE)
def entry_remove(ctx: Context, data: OneEntry) -> dict[str, Any]:
    with refusals():
        sheets.remove_entry(ctx, data.sheet, data.id)
        return _again(ctx, data.sheet)


@dataclass
class ExcludeEntry:
    sheet: UUID
    id: UUID
    reason: str


@command("scoring.entry.exclude", permission=WRITE, audiences=MANAGE)
def entry_exclude(ctx: Context, data: ExcludeEntry) -> dict[str, Any]:
    """Take an entry out of an open sheet, saying why."""
    with refusals():
        sheets.exclude_entry(ctx, data.sheet, data.id, data.reason)
        return _again(ctx, data.sheet)


# -- scorers --------------------------------------------------------------------------------------------------------
@dataclass
class AddScorer:
    sheet: UUID
    person: UUID


@command("scoring.scorer.add", permission=WRITE, audiences=MANAGE)
def scorer_add(ctx: Context, data: AddScorer) -> dict[str, Any]:
    """Name someone to score. They also need the permission to score here."""
    with refusals():
        sheets.add_scorer(ctx, data.sheet, data.person)
        return _again(ctx, data.sheet)


@dataclass
class RemoveScorer:
    sheet: UUID
    person: UUID
    reason: str


@command("scoring.scorer.remove", permission=WRITE, audiences=MANAGE)
def scorer_remove(ctx: Context, data: RemoveScorer) -> dict[str, Any]:
    """Take someone off, saying why. Their scores no longer count."""
    with refusals():
        sheets.remove_scorer(ctx, data.sheet, data.person, data.reason)
        return _again(ctx, data.sheet)


# -- one's own scores -----------------------------------------------------------------------------------------------
@query("scoring.mine.list", permission=SCORE, audiences=MANAGE)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Open sheets the caller is named to score."""
    return page_of(ctx, lambda after, limit: mine.listed(ctx, after, limit), data,
                   lambda s: {"id": s.id, "title": s.title, "opened_at": s.opened_at})


@query("scoring.mine.show", permission=SCORE, audiences=MANAGE)
def mine_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.mine(*mine.get(ctx, data.id))


@dataclass
class SaveMarks:
    id: UUID
    marks: dict[str, Any] = field(default_factory=dict)  # entry -> criterion -> {"points", "comment"}, or null


@command("scoring.mine.save", permission=SCORE, audiences=MANAGE)
def mine_save(ctx: Context, data: SaveMarks) -> dict[str, Any]:
    """Keep some scores; the others stay as they are."""
    with refusals():
        return shapes.mine(*mine.save(ctx, data.id, data.marks))


@command("scoring.mine.submit", permission=SCORE, audiences=MANAGE)
def mine_submit(ctx: Context, data: One) -> dict[str, Any]:
    """Hand in every score."""
    with refusals():
        return shapes.mine(*mine.submit(ctx, data.id))


@command("scoring.mine.take_back", permission=SCORE, audiences=MANAGE)
def mine_take_back(ctx: Context, data: One) -> dict[str, Any]:
    """Correct scores handed in, while the sheet is open."""
    with refusals():
        return shapes.mine(*mine.take_back(ctx, data.id))


@dataclass
class StepAside:
    id: UUID
    reason: str


@command("scoring.mine.step_aside", permission=SCORE, audiences=MANAGE)
def mine_step_aside(ctx: Context, data: StepAside) -> dict[str, Any]:
    """Not score this sheet, because of knowing somebody on it, say. It cannot be undone."""
    with refusals():
        mine.step_aside(ctx, data.id, data.reason)
    return {"stepped_aside": True}


OPERATIONS = [sheet_list, sheet_show, sheet_create, sheet_update, sheet_remove, sheet_open, sheet_close, sheet_cancel,
              entry_add, entry_update, entry_remove, entry_exclude, scorer_add, scorer_remove, mine_list, mine_show,
              mine_save, mine_submit, mine_take_back, mine_step_aside]
