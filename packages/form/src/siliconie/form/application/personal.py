"""What forms hold about a person, in one container: the answers they gave, and the forms they made."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export_answers(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return [{"form": r.form_id, "version": r.version, "answers": r.answers, "submitted_at": r.submitted_at,
             "updated_at": r.updated_at} for r in store().responses.of_person(person)]


def erase_answers(ctx: Context, person: UUID) -> int:
    """Erase a person's answers, and the files they uploaded with them."""
    from ..domain import questions
    from . import answers, forms

    for r in store().responses.of_person(person):
        try:
            asked = questions.questions_of(forms.version(forms.get(r.form_id), r.version).questions)
        except Exception:  # the form is gone: its files went with it
            continue
        answers.drop_files(ctx, questions.files_in(asked, r.answers))
    lost = store().responses.erase_person(person)
    for form_id, n in lost.items():
        form = store().forms.get(form_id, lock=True)
        if form is not None:
            form.responses = max(0, form.responses - n)
            store().forms.save(form)
    return sum(lost.values())


def export_forms(ctx: Context, person: UUID) -> list[dict[str, Any]]:
    return [{"id": f.id, "title": f.title, "status": f.status, "created_at": f.created_at}
            for f in store().forms.made_by(person)]


def erase_forms(ctx: Context, person: UUID) -> int:
    """A form belongs to its container's work, so it stays; only the record of who made it goes."""
    n = 0
    for f in store().forms.made_by(person):
        f.created_by = None
        store().forms.save(f)
        n += 1
    return n
