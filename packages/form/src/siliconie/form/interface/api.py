"""What other packages may call. Everything else in form is private to it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import answers
from ..application.ports import Collector, store  # noqa: F401 - Collector: the contract payment packages implement


def summary(form_id: UUID) -> dict[str, Any] | None:
    """A form's title, status and answer count, in the current container; None when there is no such form."""
    found = store().forms.get(form_id)
    if found is None:
        return None
    return {"id": found.id, "title": found.title, "status": found.status, "responses": found.responses}


PURPOSE = "form.answer"  # the purpose a collector gives the payments it asks for


def payment_settled(ctx: Any, response_id: UUID, payment_id: UUID, paid: bool) -> bool:
    """Tell form that a pay question's payment settled, in the form's place. Answers whether it was the payment
    an answer awaited."""
    return answers.payment_settled(ctx, response_id, payment_id, paid) is not None
