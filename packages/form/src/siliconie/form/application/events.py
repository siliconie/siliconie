"""Form's events. They carry ids and numbers, never answers."""
from uuid import UUID

from siliconie.kernel import event


@event("form.form.created")
class FormCreated:
    form: UUID
    creator: UUID | None


@event("form.form.published")
class FormPublished:
    form: UUID
    version: int
    new_version: bool


@event("form.form.closed")
class FormClosed:
    form: UUID


@event("form.form.archived")
class FormArchived:
    form: UUID


@event("form.response.submitted")
class ResponseSubmitted:
    form: UUID
    response: UUID
    version: int
    respondent: UUID | None
    changed: bool  # an earlier answer was changed rather than a new one given


@event("form.response.deleted")
class ResponseDeleted:
    form: UUID
    response: UUID


@event("form.response.paid")
class ResponsePaid:
    """The payment a pay question asked for settled: ``paid``, or it failed."""

    form: UUID
    response: UUID
    paid: bool


ALL = [FormCreated, FormPublished, FormClosed, FormArchived, ResponseSubmitted, ResponseDeleted, ResponsePaid]
