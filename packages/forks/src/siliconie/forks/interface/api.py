"""What other packages may use of forks, inside their own operations. Errors are the kernel's.

    from siliconie.forks.interface import api as forks

    made = forks.copy(ctx, original_id, title="Our own course", subject_type="courses.course", subject_id=course.id)
    forks.fetch(ctx, made["repository"])                  # what the original got since
    found = forks.preview(ctx, made["repository"])        # what taking it in would do, as merging.preview
    forks.update(ctx, made["repository"], source_seen=..., target_seen=...)
    forks.send(ctx, made["repository"], "Clearer tools", seen=main_head)

``ctx`` is the person's, in the place of the copy. Check that they may do this there; whether they may have the original
is checked here, from its offer. A package that manages its own kind of repository uses this, as the general operations
leave those out, and makes its own record for the copy."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from ..application import copying, offering, returning
from ..application.ports import refusals
from . import shapes


def offer(ctx: Context, repository_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offering.offer_of(ctx, repository_id))


def set_offer(ctx: Context, repository_id: Any, *, who: str, licence: str, note: str = "", attribution: str = "",
              returns: bool = True) -> dict[str, Any]:
    with refusals():
        return shapes.offer(offering.set_offer(ctx, repository_id, who=who, licence=licence, note=note,
                                               attribution=attribution, returns=returns))


def original(ctx: Context, repository_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.original(offering.reach(ctx, repository_id))


def copy(ctx: Context, original_id: Any, *, title: str = "", licence: str = "", at: Any = None,
         subject_type: str = "", subject_id: Any = "") -> dict[str, Any]:
    with refusals():
        return shapes.full(copying.copy(ctx, original_id, title=title, licence=licence, at=at,
                                        subject_type=subject_type, subject_id=subject_id))


def show(ctx: Context, repository_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.full(copying.get(ctx, repository_id))


def news(ctx: Context, repository_id: Any) -> dict[str, Any] | None:
    """What the original got since it was last fetched, as ``versions.compare`` shows it; None for nothing."""
    with refusals():
        return copying.news(ctx, repository_id)


def fetch(ctx: Context, repository_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.full(copying.fetch(ctx, repository_id))


def preview(ctx: Context, repository_id: Any, **given: Any) -> dict[str, Any]:
    with refusals():
        return copying.preview(ctx, repository_id, **given)


def update(ctx: Context, repository_id: Any, *, source_seen: Any, target_seen: Any, manager: bool = True,
           **given: Any) -> dict[str, Any]:
    with refusals():
        return copying.update(ctx, repository_id, manager=manager, source_seen=source_seen, target_seen=target_seen,
                              **given)


def changes(ctx: Context, repository_id: Any) -> dict[str, Any]:
    """What the copy has that the original does not, as ``versions.compare`` shows it."""
    with refusals():
        return returning.changes(ctx, repository_id)


def send(ctx: Context, repository_id: Any, title: str, description: str = "", *, seen: Any,
         items: list[Any] | None = None) -> dict[str, Any]:
    """``{"id", "proposal"}``: the proposal is in the original's place."""
    with refusals():
        made = returning.send(ctx, repository_id, title, description, seen=seen, items=items)
        return {"id": made.id, "proposal": made.proposal_id}


def sent(ctx: Context, repository_id: Any) -> list[dict[str, Any]]:
    with refusals():
        return [shapes.sent(x, p) for x, p in returning.listed(ctx, repository_id)]


def withdraw(ctx: Context, sent_id: Any) -> None:
    with refusals():
        returning.withdraw(ctx, sent_id)
