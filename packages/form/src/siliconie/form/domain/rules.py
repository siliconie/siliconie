"""A form's life, its settings, and when it takes answers.

    draft --publish--> published --close--> closed --publish--> published
    and from any of them --archive--> archived (final)

Publishing freezes the draft as a new version when the questions changed since the last one. A form takes answers
while it is published, before ``closes_at``, and below ``max_responses``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .entities import ARCHIVED, AUDIENCES, CLOSED, DRAFT, PUBLIC, PUBLISHED, Form
from .errors import Blocked, Rejected

TITLE_LENGTH = 200
DESCRIPTION_LENGTH = 5000
CONFIRMATION_LENGTH = 2000
MAX_RESPONSES = 1_000_000

MOVES = {  # action -> (from, to)
    "publish": ((DRAFT, PUBLISHED, CLOSED), PUBLISHED),
    "close": ((PUBLISHED,), CLOSED),
    "archive": ((DRAFT, PUBLISHED, CLOSED), ARCHIVED),
}


def move(form: Form, action: str) -> str:
    allowed, to = MOVES[action]
    if form.status not in allowed:
        raise Blocked(f"form_{form.status}", "This form cannot do that in its current state.")
    return to


def editable(form: Form) -> None:
    if form.status == ARCHIVED:
        raise Blocked("form_archived", "This form is archived.")


def check_title(value: Any) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        raise Rejected("title", "required")
    if len(cleaned) > TITLE_LENGTH:
        raise Rejected("title", "too_long")
    return cleaned


def check_text(value: Any, field: str, limit: int) -> str:
    cleaned = str(value or "").strip()
    if len(cleaned) > limit:
        raise Rejected(field, "too_long")
    return cleaned


def check_settings(form: Form) -> None:
    """The answering settings make sense together."""
    if form.audience not in AUDIENCES:
        raise Rejected("audience", "unknown_audience")
    if form.max_responses is not None and not 1 <= form.max_responses <= MAX_RESPONSES:
        raise Rejected("max_responses", "out_of_range")
    if form.audience == PUBLIC and form.one_per_person:
        raise Rejected("one_per_person", "needs_signed_in_answers")
    if form.audience == PUBLIC and form.editable:
        raise Rejected("editable", "needs_signed_in_answers")


def aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def taking_answers(form: Form, now: datetime) -> str | None:
    """None when the form takes an answer now, else a code saying why not."""
    if form.status != PUBLISHED:
        return "form_not_open"
    if form.closes_at is not None and aware(now) >= aware(form.closes_at):
        return "form_past_closing"
    if form.max_responses is not None and form.responses >= form.max_responses:
        return "form_full"
    return None


def same_questions(a_sections: list, a_questions: list, b_sections: list, b_questions: list) -> bool:
    return a_sections == b_sections and a_questions == b_questions

