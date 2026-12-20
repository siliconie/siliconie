"""What other packages may use of proposals, inside their own operations. Errors are the kernel's.

    from siliconie.proposals.interface import api as proposals

    made = proposals.create(ctx, repo_id, "Clearer safety rules")      # on a new branch from the main one
    proposals.save(ctx, made["id"], [...], seen=made_branch_head)
    proposals.send(ctx, made["id"])
    proposals.review(ctx, made["id"], "good", seen=head)
    proposals.accept(ctx, made["id"], source_seen=head, target_seen=main_head)

``ctx`` is the acting person's, in the repository's place. Who wrote a proposal is checked here; who may see, review
and accept is for the caller to check, as for a kind of repository its package manages itself. Listen to
``proposals.proposal.changed`` to tell people about those."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import deciding, proposing
from ..application.ports import refusals, store
from . import shapes


def create(ctx: Context, repository_id: Any, title: str, description: str = "", *, source: Any = None,
           target: Any = None, at: Any = None) -> dict[str, Any]:
    """On a branch with the work, or a new one from the target, or from its earlier revision ``at``."""
    with refusals():
        return shapes.proposal(proposing.create(ctx, repository_id, title, description, source=source, target=target,
                                                at=at, any_branch=True))


def show(ctx: Context, proposal_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.full(ctx, proposing.get(ctx, proposal_id))


def of_repository(ctx: Context, repository_id: UUID, kind: str, *, statuses: list[str] | None = None,
                  after: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """Newest first, everybody's drafts too. ``kind`` is the repository's."""
    from ..domain.entities import STATUSES

    return [shapes.proposal(p) for p in store().proposals.page(
        ctx.container.id, [kind], repository_id, statuses or list(STATUSES), None, None, after, limit)]


def update(ctx: Context, proposal_id: Any, **given: Any) -> dict[str, Any]:
    """Change its ``title`` or ``description``."""
    with refusals():
        return shapes.proposal(proposing.change(ctx, proposal_id, given))


def save(ctx: Context, proposal_id: Any, changes: list[dict[str, Any]], *, seen: Any, message: str = ""
         ) -> dict[str, Any]:
    with refusals():
        return proposing.save(ctx, proposal_id, changes, seen, message)


def put(ctx: Context, proposal_id: Any, items: list[dict[str, Any]], *, merged: Any = None, message: str = ""
        ) -> dict[str, Any]:
    """Make a whole tree from another repository the proposal's work, as ``versions.put`` takes it."""
    with refusals():
        return proposing.put(ctx, proposal_id, items, merged, message)


def behind(ctx: Context, proposal_id: Any, **given: Any) -> dict[str, Any]:
    """What bringing the target's news into the proposal would do, as ``merging.preview`` shows it."""
    with refusals():
        return proposing.behind(ctx, proposal_id, **given)


def catch_up(ctx: Context, proposal_id: Any, *, source_seen: Any, target_seen: Any, **given: Any) -> dict[str, Any]:
    """``source_seen`` is the target's head here: it is the one that is merged."""
    with refusals():
        return proposing.catch_up(ctx, proposal_id, source_seen=source_seen, target_seen=target_seen, **given)


def send(ctx: Context, proposal_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(proposing.send(ctx, proposal_id))


def review(ctx: Context, proposal_id: Any, verdict: str, note: str = "", *, seen: Any) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.review(ctx, proposal_id, verdict, note, seen))


def preview(ctx: Context, proposal_id: Any, **given: Any) -> dict[str, Any]:
    with refusals():
        return deciding.preview(ctx, proposal_id, **given)


def accept(ctx: Context, proposal_id: Any, *, source_seen: Any, target_seen: Any, items: list[Any] | None = None,
           settled: list[dict[str, Any]] | None = None, note: str = "", finish: bool = False, manager: bool = True
           ) -> dict[str, Any]:
    """``{"proposal", "revision"}``. ``manager`` False refuses a protected target."""
    with refusals():
        p, made = deciding.accept(ctx, proposal_id, source_seen=source_seen, target_seen=target_seen, items=items,
                                  settled=settled, note=note, finish=finish, manager=manager)
        return {"proposal": shapes.proposal(p), "revision": made}


def refuse(ctx: Context, proposal_id: Any, note: str) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.refuse(ctx, proposal_id, note))


def withdraw(ctx: Context, proposal_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.withdraw(ctx, proposal_id))


def replace(ctx: Context, proposal_id: Any, by: Any, note: str = "") -> dict[str, Any]:
    with refusals():
        return shapes.proposal(deciding.replace(ctx, proposal_id, by, note))


def credits(ctx: Context, repository_id: UUID, revision_id: UUID | None = None, *, after: str | None = None,
            limit: int = 200) -> list[dict[str, Any]]:
    """Who had a part in the revisions that came from proposals, newest first."""
    return [shapes.credit(x) for x in store().credits.of(repository_id, revision_id, after, limit)]
