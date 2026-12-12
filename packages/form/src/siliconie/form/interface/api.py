"""What other packages may call. Everything else in form is private to it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import answers, forms
from ..application.ports import Collector, store  # noqa: F401 - Collector: the contract payment packages implement
from ..domain import questions


def summary(form_id: UUID) -> dict[str, Any] | None:
    """A form's title, status and answer count, in the current container; None when there is no such form."""
    found = store().forms.get(form_id)
    if found is None:
        return None
    return {"id": found.id, "title": found.title, "status": found.status, "responses": found.responses}


def for_payers(form_id: UUID) -> dict[str, Any] | None:
    """A form that another package, such as a payment link, may ask people to answer first, in the current
    container: its title, status and audience, and whether it asks for a payment itself. None when there is no
    such form."""
    found = store().forms.get(form_id)
    if found is None:
        return None
    asked = questions.questions_of(forms.version(found).questions) if found.version else []
    return {"id": found.id, "title": found.title, "status": found.status, "audience": found.audience,
            "pay": questions.pay_question(asked) is not None}


def response(form_id: UUID, response_id: UUID) -> dict[str, Any] | None:
    """One answer to a form in the current container: who gave it and when. None when there is no such answer."""
    found = store().responses.get(form_id, response_id)
    if found is None:
        return None
    return {"id": found.id, "form": found.form_id, "respondent": found.respondent_id,
            "submitted_at": found.submitted_at}


def answer(response_id: UUID) -> dict[str, Any] | None:
    """Any answer, wherever it is: its form and the form's title, its place, and who gave it (None when anonymous).
    None when there is no such answer."""
    from siliconie.kernel.isolation import system_context

    with system_context():
        home = store().responses.home(response_id)
    if home is None:
        return None
    form_id, place = home
    with system_context(place):
        found, form = store().responses.get(form_id, response_id), store().forms.get(form_id)
    if found is None or form is None:
        return None
    return {"id": found.id, "form": form.id, "form_title": form.title, "container": place,
            "respondent": found.respondent_id, "submitted_at": found.submitted_at}


RESOURCE = forms.RESOURCE  # the resource answers are read on: form.response.read on ("form.form", form id)
ANSWERS_READ = "form.response.read"


PURPOSE = "form.answer"  # the purpose a collector gives the payments it asks for


def payment_settled(ctx: Any, response_id: UUID, payment_id: UUID, paid: bool) -> bool:
    """Tell form that a pay question's payment settled, in the form's place. Answers whether it was the payment
    an answer awaited."""
    return answers.payment_settled(ctx, response_id, payment_id, paid) is not None
