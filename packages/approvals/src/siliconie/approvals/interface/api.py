"""What other packages may use of approvals, inside their own operations. Errors are the kernel's.

    from siliconie.approvals.interface.api import About, Subject, fingerprint
    from siliconie.approvals.interface import api as approvals

    approvals.ask(ctx, "tender.award", award.id, note="Lowest complete bid")
    approvals.stands(ctx, "tender.award", award.id)     # approved, and not changed since
    approvals.drop(ctx, "tender.award", award.id)       # the award was cancelled

Plug in a ``Subject`` for your type and declare that it implements ``approvals.subject``: it says what is asked, who
worked on it, and carries out the answer. Check that the caller may ask before calling ``ask``: approvals does not."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from ..application import requests
from ..application.ports import About, Subject, fingerprint, refusals  # noqa: F401 - for packages with subjects
from ..domain.entities import Request  # noqa: F401 - what a Subject is told about
from . import shapes


def ask(ctx: Context, subject_type: str, subject_id: Any, note: str = "") -> dict[str, Any]:
    """Ask for approval in ``ctx.container``. The answer's ``status`` is ``approved`` at once where the place needs
    none."""
    with refusals():
        return shapes.requests([requests.ask(ctx, subject_type, subject_id, note)])[0]


def latest(ctx: Context, subject_type: str, subject_id: Any) -> dict[str, Any] | None:
    """The last request for a thing. The caller decides who may see it."""
    found = requests.latest(ctx, subject_type, subject_id)
    return shapes.requests([found])[0] if found else None


def stands(ctx: Context, subject_type: str, subject_id: Any) -> bool:
    with refusals():
        return requests.stands(ctx, subject_type, subject_id)


def drop(ctx: Context, subject_type: str, subject_id: Any) -> bool:
    """Take back what waits for a thing; whether anything did."""
    with refusals():
        return requests.drop(ctx, subject_type, subject_id) is not None


def wanted(ctx: Context, subject_type: str) -> bool:
    """Whether the place, or one above it, set a flow for such things itself. For packages that go on without an
    approval where nobody asked for one; ``ask`` uses the usual flow there."""
    return requests.wanted(ctx, subject_type)


def answers(ctx: Context, subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """What people answered to the last request for a thing: ``{"person", "answer", "note", "at"}``, oldest first. The
    caller decides who may see it."""
    return [{"person": d.person_id, "answer": d.answer, "note": d.note, "at": d.created_at}
            for d in requests.answers(ctx, subject_type, subject_id)]
