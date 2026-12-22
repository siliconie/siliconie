"""Where scoring is installed, an interview with a scorecard gets a sheet its interviewers score, each alone; the
candidate's score is the sheet's result."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.scoring.interface import api as scoring

from ..application.ports import Scorecards
from ..domain.errors import Rejected

OWNER = "hiring.interview"


@plugin("hiring_scoring", default=True)
class Sheets(Scorecards):
    def check(self, criteria: Any) -> list[dict[str, Any]]:
        out = scoring.checked(criteria)
        if sum(Decimal(str(c.get("weight") or 0)) for c in out) != 100:
            raise Rejected("criteria", "criteria_weights_not_100")
        return out

    def start(self, ctx: Any, interview: UUID, title: str, label: str, criteria: list[dict[str, Any]],
              interviewers: list[UUID]) -> UUID | None:
        sheet = scoring.create(ctx, OWNER, interview, {"title": title[:200], "criteria": criteria})
        scoring.add_entry(ctx, OWNER, sheet["id"], label[:200] or "Candidate", subject_id=interview)
        for person in interviewers:
            scoring.add_scorer(ctx, OWNER, sheet["id"], person)
        return scoring.open_sheet(ctx, OWNER, sheet["id"])["id"]

    def finish(self, ctx: Any, sheet: UUID) -> Decimal | None:
        results = scoring.close(ctx, OWNER, sheet)["results"] or []
        total = results[0].get("total") if results else None
        return Decimal(str(total)) if total is not None else None

    def drop(self, ctx: Any, sheet: UUID, reason: str) -> None:
        scoring.cancel(ctx, OWNER, sheet, reason)


PLUGINS = [Sheets]
LISTENERS: list[Any] = []
