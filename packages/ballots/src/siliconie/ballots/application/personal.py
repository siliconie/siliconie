"""A person's data in ballots: where they could vote and whether they did, and what they chose where it was not
secret. A secret choice names nobody, so it is not theirs to export or erase."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"ballots": [{"ballot": str(x.ballot_id), "voted_at": str(x.voted_at or "")}
                        for x in s.electors.everywhere(person)],
            "choices": [{"ballot": str(c.ballot_id), "option": str(c.option_id)} for c in s.choices.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Their open choices stop naming them: the counts stay as they were."""
    return store().choices.forget(person)
