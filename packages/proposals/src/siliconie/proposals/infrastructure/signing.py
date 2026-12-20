"""Sign-offs through approvals, in places that set a flow for proposals. Elsewhere whoever may accept just does: the
usual flow of approvals would leave a person who works alone without anybody to ask."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id, on, plugin

from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint

from ..application import deciding, proposing
from ..application.ports import SignOff, as_uuid, now, store
from ..domain import entities as e
from ..domain.errors import Refused


@plugin("approvals")
class ThroughApprovals(SignOff):
    def wanted(self, ctx: Context, p: e.Proposal) -> bool:
        return approvals.wanted(ctx, e.PROPOSAL)

    def ask(self, ctx: Context, p: e.Proposal) -> None:
        approvals.drop(ctx, e.PROPOSAL, p.id)
        approvals.ask(ctx, e.PROPOSAL, p.id, note=p.description[:2000])

    def state(self, ctx: Context, p: e.Proposal) -> str:
        if approvals.stands(ctx, e.PROPOSAL, p.id):
            return "approved"
        last = approvals.latest(ctx, e.PROPOSAL, p.id)
        same = p.sent_head == proposing.head(ctx, p)
        return "waiting" if last is not None and last["status"] == "waiting" and same else "needed"

    def agreed(self, ctx: Context, p: e.Proposal) -> list[UUID]:
        return [x["person"] for x in approvals.answers(ctx, e.PROPOSAL, p.id) if x["answer"] == "approve"]

    def drop(self, ctx: Context, p: e.Proposal) -> None:
        approvals.drop(ctx, e.PROPOSAL, p.id)


@plugin("proposals_proposal", default=True)
class Proposals(Subject):
    type = e.PROPOSAL
    label = "Proposals"

    def describe(self, ctx: Context, subject_id: str) -> About | None:
        try:
            p = proposing.get(ctx, subject_id)
        except Refused:
            return None
        if not p.live:
            return None
        return About(title=f"#{p.number} {p.title}", fingerprint=fingerprint(proposing.head(ctx, p), p.target_id),
                     involved=tuple(proposing.workers(ctx, p)))

    def link(self, ctx: Context, subject_id: str) -> str:
        return f"/proposals/{subject_id}"


@on("approvals.request.finished")
def answered(ctx: Context, event: Any) -> None:
    """Somebody who was asked said no: it goes back to its author with what they wrote."""
    if event.subject_type != e.PROPOSAL or event.status != "rejected":
        return
    p = store().proposals.get(as_uuid(event.subject_id, "no_such_proposal"), lock=True)
    if p is None or p.status != e.OPEN:
        return
    last = approvals.latest(ctx, e.PROPOSAL, p.id)
    if last is None or last["id"] != event.request:  # it was sent again since
        return
    for x in approvals.answers(ctx, e.PROPOSAL, p.id):
        if x["answer"] == "reject" and p.sent_head is not None:
            store().reviews.add(e.Review(id=new_id(), proposal_id=p.id, verdict=e.CHANGES, head_id=p.sent_head,
                                         note=x["note"], person_id=x["person"], created_at=now()))
    deciding.send_back(ctx, p, "unsigned")


PLUGINS = [ThroughApprovals, Proposals]
LISTENERS = [answered]
