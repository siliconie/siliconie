"""Where approvals is installed and a place sets a flow for leave requests, they go through it instead of to the
person's manager."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.approvals.interface import api as approvals
from siliconie.approvals.interface.api import About, Subject, fingerprint
from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, plugin

from ..application import requests
from ..application.ports import Flow, refusals, store
from ..domain import entities as e


@plugin("leave_flow", default=True)
class Flows(Flow):
    def wanted(self, ctx: Any) -> bool:
        return approvals.wanted(ctx, e.REQUEST)

    def ask(self, ctx: Any, request_id: UUID, note: str) -> str:
        return approvals.ask(ctx, e.REQUEST, request_id, note=note)["status"]

    def drop(self, ctx: Any, request_id: UUID) -> None:
        approvals.drop(ctx, e.REQUEST, request_id)


@plugin("leave_requests", default=True)
class Requests(Subject):
    type = e.REQUEST
    label = "Leave requests"

    def describe(self, ctx: Context, subject_id: str) -> About | None:
        r = store().requests.get(UUID(subject_id))
        if r is None or r.container_id != ctx.container.id or r.status != e.PENDING or r.via != e.BY_FLOW:
            return None
        k = store().kinds.get(r.kind_id)
        who = identity.actors([r.person_id]).get(r.person_id)
        title = f"{who.display_name if who else ''}: {k.name if k else ''}, {r.start_on} to {r.end_on}"
        return About(title=title[:200], involved=(r.person_id,),
                     fingerprint=fingerprint(r.kind_id, r.start_on, r.end_on, r.days))

    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        with refusals():
            requests.finish(ctx, UUID(subject_id), e.APPROVED, ctx.actor.id, "")

    def rejected(self, ctx: Context, subject_id: str, request: Any) -> None:
        with refusals():
            requests.finish(ctx, UUID(subject_id), e.REJECTED, ctx.actor.id, "")

    def link(self, ctx: Any, subject_id: str) -> str:
        return f"/leave/requests/{subject_id}"


PLUGINS = [Flows, Requests]
LISTENERS: list[Any] = []
