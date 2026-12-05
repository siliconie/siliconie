"""Join requests: a person asks to join a protected container, and an administrator decides."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import Context, NotFound, new_id

from ..domain import rules
from ..domain.entities import APPROVED, PENDING, REJECTED, REQUESTED, WITHDRAWN, Container, JoinRequest
from ..domain.errors import Blocked
from .events import JoinRequestDecided, JoinRequestMade
from .members import admit
from .ports import now, refusals, store


def make(ctx: Context, container: Container, note: str = "") -> JoinRequest:
    s = store()
    with refusals():
        if not container.active:
            raise Blocked("container_not_active", "This container is not active.")
        if not rules.takes_requests(container.visibility):
            raise Blocked("requests_closed", "This container does not take requests to join.")
        m = s.memberships.get(container.id, ctx.actor.id)
        rules.check_join(m.status if m else None)
        latest = s.requests.latest(container.id, ctx.actor.id)
        if latest is not None and latest.status == PENDING:
            raise Blocked("already_requested", "You have already asked to join.")
        note = rules.check_description(note)
    req = JoinRequest(id=new_id(), container_id=container.id, person_id=ctx.actor.id, note=note, created_at=now())
    s.requests.add(req)
    ctx.changed("join_request", resource=req.id)
    ctx.emit(JoinRequestMade(container=container.id, request=req.id, person=ctx.actor.id))
    return req


def mine(ctx: Context, container: Container) -> JoinRequest | None:
    return store().requests.latest(container.id, ctx.actor.id)


def _pending(container: Container, request_id: UUID) -> JoinRequest:
    req = store().requests.get(request_id)
    if req is None or req.container_id != container.id:
        raise NotFound(code="join_request_not_found")
    with refusals():
        if req.status != PENDING:
            raise Blocked(f"join_request_{req.status}", "This request was already decided.")
    return req


def withdraw(ctx: Context, container: Container) -> JoinRequest:
    req = mine(ctx, container)
    if req is None:
        raise NotFound(code="join_request_not_found")
    req = _pending(container, req.id)
    req.status, req.decided_at, req.decided_by = WITHDRAWN, now(), ctx.actor.id
    store().requests.save(req)
    return req


def decide(ctx: Context, container: Container, request_id: UUID, approve: bool) -> JoinRequest:
    req = _pending(container, request_id)
    if approve:
        admit(ctx, container, req.person_id, origin=REQUESTED, origin_id=str(req.id))
    req.status, req.decided_at, req.decided_by = (APPROVED if approve else REJECTED), now(), ctx.actor.id
    store().requests.save(req)
    ctx.changed("status", resource=req.id)
    ctx.emit(JoinRequestDecided(container=container.id, request=req.id, person=req.person_id, status=req.status))
    return req
