"""Invitations: by email, to a known person, or a link anyone holding it may use. The code is shown once, to its
maker (or sent by email), and kept only as a digest."""
from __future__ import annotations

import secrets
from collections.abc import Iterable
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Address, Conflict, Context, NotFound, new_id
from siliconie.kernel.delivery import send

from siliconie.identity.interface import api as identity

from ..domain import rules
from ..domain.entities import (ACCEPTED, ACTOR, CANCELLED, DECLINED, EMAIL, INVITATION_TYPES, INVITED, LINK, PENDING,
                               Container, Invitation)
from ..domain.errors import Blocked, Rejected
from .containers import setting
from .events import InvitationAccepted, InvitationCreated
from .members import admit
from .ports import check_promised, digest, now, refusals, store

CODE_PREFIX = "inv_"
MAX_DAYS = 90


def new_code() -> str:
    return CODE_PREFIX + secrets.token_urlsafe(24)


def create(ctx: Context, container: Container, *, type: str, email: str = "", invitee: UUID | None = None,
           roles: Iterable[str] = (), max_uses: int | None = 1, days: int | None = None) -> tuple[Invitation, str]:
    """Make an invitation; returns it and its code. An email invitation's code goes by email."""
    s = store()
    with refusals():
        if type not in INVITATION_TYPES:
            raise Rejected("type", "invalid")
        if not container.active:
            raise Blocked("container_not_active", "This container is not active.")
        if not setting("container.invitations.open", container):
            raise Blocked("invitations_closed", "This container does not take invitations.")
        roles = rules.check_roles(roles)
        if type == EMAIL:
            email = rules.normalise_email(email)
        else:
            email = ""
        if type == ACTOR:
            found = identity.actor(invitee) if invitee else None
            if found is None or found.kind != "person":
                raise Rejected("invitee", "unknown")
            m = s.memberships.get(container.id, invitee)
            if m is not None and m.active:
                raise Blocked("already_member", "That person is already a member.")
        else:
            invitee = None
        if type == LINK:
            if max_uses is not None and not 1 <= max_uses <= 10000:
                raise Rejected("max_uses", "out_of_range")
        else:
            max_uses = 1
        if days is not None and not 1 <= days <= MAX_DAYS:
            raise Rejected("days", "out_of_range")
    check_promised(ctx, container.id, roles)
    at = now()
    lifetime = timedelta(days=days) if days else timedelta(seconds=setting("container.invitation.lifetime", container))
    code = new_code()
    inv = Invitation(id=new_id(), container_id=container.id, type=type, code_digest=digest("invitation", code),
                     roles=roles, email=email, invitee_id=invitee, max_uses=max_uses, expires_at=at + lifetime,
                     created_by=ctx.actor.id, created_at=at)
    s.invitations.add(inv)
    ctx.changed("invitation", resource=inv.id)
    ctx.emit(InvitationCreated(container=container.id, invitation=inv.id, type=type))
    if type == EMAIL:
        send(ctx, Address("email", email), "container.invitation",
             {"name": container.display_name or container.name, "code": code, "container": str(container.id),
              "days": lifetime.days}, sensitive=True)
    return inv, code


def by_code(ctx: Context, code: str) -> Invitation:
    """The invitation a code opens, in the container the request runs in."""
    found = store().invitations.by_digest(digest("invitation", code or ""))
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="invitation_not_found")
    return found


def find(code: str) -> Invitation:
    """The open invitation a code belongs to, wherever it is: so a person holding only the code learns which
    place it opens. A used, closed or expired one is not found."""
    found = store().invitations.by_digest(digest("invitation", code or ""))
    if found is None or status_of(found) != PENDING:
        raise NotFound(code="invitation_not_found")
    return found


def status_of(inv: Invitation) -> str:
    if inv.status == PENDING and inv.expires_at is not None and inv.expires_at <= now():
        return "expired"
    return inv.status


def accept(ctx: Context, container: Container, code: str) -> Any:
    inv = by_code(ctx, code)
    emails = identity.verified_emails(ctx.actor.id) if inv.type == EMAIL else []
    refusal = rules.invitation_refusal(inv, ctx.actor.id, emails, now())
    if refusal is not None:
        raise _blocked(refusal)
    membership = admit(ctx, container, ctx.actor.id, origin=INVITED, origin_id=str(inv.id), roles=inv.roles)
    inv.uses += 1
    if inv.max_uses is not None and inv.uses >= inv.max_uses:
        inv.status, inv.closed_at = ACCEPTED, now()
    store().invitations.save(inv)
    ctx.emit(InvitationAccepted(container=container.id, invitation=inv.id, member=ctx.actor.id))
    return membership


def _blocked(code: str) -> Conflict:
    return Conflict("This invitation cannot be used.", code=code)


def decline(ctx: Context, code: str) -> Invitation:
    """The invited person says no. Only for an invitation made for them."""
    inv = by_code(ctx, code)
    emails = identity.verified_emails(ctx.actor.id) if inv.type == EMAIL else []
    if inv.type == LINK:
        raise _blocked("invitation_is_a_link")
    refusal = rules.invitation_refusal(inv, ctx.actor.id, emails, now())
    if refusal is not None:
        raise _blocked(refusal)
    inv.status, inv.closed_at = DECLINED, now()
    store().invitations.save(inv)
    return inv


def cancel(ctx: Context, container: Container, invitation_id: UUID) -> Invitation:
    inv = store().invitations.get(invitation_id)
    if inv is None or inv.container_id != container.id:
        raise NotFound(code="invitation_not_found")
    if inv.status != PENDING:
        raise _blocked(f"invitation_{inv.status}")
    inv.status, inv.closed_at = CANCELLED, now()
    store().invitations.save(inv)
    ctx.changed("status", resource=inv.id)
    return inv
