"""What other packages may use of scoring, inside their own operations. Errors are the kernel's.

    from siliconie.scoring.interface import api as scoring

    sheet = scoring.create(ctx, "tender.tender", tender.id, {"title": "Evaluation", "criteria": [
        {"key": "price", "title": "Price", "kind": "lowest", "weight": 60},
        {"key": "method", "title": "Method", "weight": 40, "max": 10, "pass_mark": 5}]})
    scoring.add_entry(ctx, "tender.tender", sheet["id"], "Asha Builders", subject_id=bid.id)
    scoring.add_scorer(ctx, "tender.tender", sheet["id"], person)
    scoring.open_sheet(ctx, "tender.tender", sheet["id"])
    scoring.set_values(ctx, "tender.tender", sheet["id"], entry, {"price": "1200000"})   # prices opened last
    scoring.close(ctx, "tender.tender", sheet["id"])["results"]

A sheet made here belongs to ``owner`` (your type): the place's staff can follow it and its scorers can score it, and
only calls naming the same owner change it. Check who may do so before calling: scoring does not."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import sheets
from ..application.ports import refusals, store
from ..domain import rules
from . import shapes
from .manage import full


def checked(criteria: Any) -> list[dict[str, Any]]:
    """Criteria as they would be kept, or an error naming what is wrong: to check them before there is a sheet."""
    with refusals():
        return [shapes.criterion(c) for c in rules.criteria(criteria)]


def create(ctx: Context, owner: str, subject_id: Any, given: dict[str, Any]) -> dict[str, Any]:
    if not owner:
        raise ValueError("say which type the sheet is for")
    with refusals():
        return full(sheets.create(ctx, given, owner=owner, subject_id=subject_id))


def change(ctx: Context, owner: str, sheet_id: Any, given: dict[str, Any]) -> dict[str, Any]:
    with refusals():
        return full(sheets.change(ctx, sheet_id, given, owner=owner))


def show(ctx: Context, sheet_id: Any) -> dict[str, Any]:
    """The sheet as staff see it: scores and results only once it is closed."""
    with refusals():
        return full(sheets.get(ctx, sheet_id))


def about(ctx: Context, owner: str, subject_id: Any) -> list[dict[str, Any]]:
    return [shapes.sheet(s) for s in store().sheets.about(ctx.container.id, owner, str(subject_id))]


def add_entry(ctx: Context, owner: str, sheet_id: Any, label: str, *, subject_id: Any = "",
              values: dict[str, Any] | None = None) -> UUID:
    """The entry's id. Scorers see the label: give a number instead of a name to keep them from knowing who it is."""
    with refusals():
        return sheets.add_entry(ctx, sheet_id, label, values, subject_id=subject_id, owner=owner).id


def set_values(ctx: Context, owner: str, sheet_id: Any, entry_id: Any, values: dict[str, Any]) -> None:
    with refusals():
        sheets.change_entry(ctx, sheet_id, entry_id, values=values, owner=owner)


def exclude(ctx: Context, owner: str, sheet_id: Any, entry_id: Any, reason: str) -> None:
    with refusals():
        sheets.exclude_entry(ctx, sheet_id, entry_id, reason, owner=owner)


def add_scorer(ctx: Context, owner: str, sheet_id: Any, person: UUID) -> None:
    with refusals():
        sheets.add_scorer(ctx, sheet_id, person, owner=owner)


def remove_scorer(ctx: Context, owner: str, sheet_id: Any, person: UUID, reason: str) -> None:
    with refusals():
        sheets.remove_scorer(ctx, sheet_id, person, reason, owner=owner)


def open_sheet(ctx: Context, owner: str, sheet_id: Any) -> dict[str, Any]:
    with refusals():
        return full(sheets.open_(ctx, sheet_id, owner=owner))


def close(ctx: Context, owner: str, sheet_id: Any) -> dict[str, Any]:
    with refusals():
        return full(sheets.close(ctx, sheet_id, owner=owner))


def cancel(ctx: Context, owner: str, sheet_id: Any, reason: str) -> None:
    with refusals():
        sheets.cancel(ctx, sheet_id, reason, owner=owner)
