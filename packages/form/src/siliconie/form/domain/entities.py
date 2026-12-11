"""What forms keep: a form and its draft, the versions it was published as, and the answers people gave."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

DRAFT, PUBLISHED, CLOSED, ARCHIVED = "draft", "published", "closed", "archived"
STATUSES = (DRAFT, PUBLISHED, CLOSED, ARCHIVED)

PUBLIC, SIGNED_IN, MEMBERS = "public", "signed_in", "members"
AUDIENCES = (PUBLIC, SIGNED_IN, MEMBERS)
"""Who may answer. public: anyone with the link, signed in or not. signed_in: anyone signed in. members: the
members of the form's container (and of the containers above it)."""


@dataclass
class Form:
    """A form. Its draft (``sections`` and ``questions``) is what its makers edit; people answer the version it was
    last published as. ``revision`` grows with each saved draft, so two editors cannot overwrite each other."""

    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    status: str = DRAFT
    sections: list[dict[str, Any]] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    revision: int = 0
    version: int = 0  # the published version answered now; 0 before the first publication
    audience: str = SIGNED_IN
    one_per_person: bool = False
    editable: bool = False  # a person may change their answer while the form takes answers
    closes_at: datetime | None = None
    max_responses: int | None = None
    confirmation: str = ""  # shown after an answer is sent
    responses: int = 0
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    published_at: datetime | None = None


@dataclass
class Version:
    """The questions as they were when the form was published. Answers keep the version they answered."""

    id: UUID
    form_id: UUID
    number: int
    sections: list[dict[str, Any]] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    published_by: UUID | None = None
    published_at: datetime | None = None


# How a response's payment went
WAITING, PAID, PAYMENT_FAILED = "waiting", "paid", "failed"


@dataclass
class Response:
    """One person's answers to one version of a form. ``respondent_id`` is empty for an anonymous answer."""

    id: UUID
    form_id: UUID
    version: int
    respondent_id: UUID | None = None
    answers: dict[str, Any] = field(default_factory=dict)  # {question id: value}
    submitted_at: datetime | None = None
    updated_at: datetime | None = None
    payment_status: str = ""  # with a pay question answered: waiting, paid or failed
    payment_id: UUID | None = None  # the payment; or, when others pay, the Pay For Me request
