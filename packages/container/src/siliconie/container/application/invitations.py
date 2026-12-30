"""Invitations: by email, to a known person, or a link anyone holding it may use. The code is shown once, to its
maker (or sent by email), and kept only as a digest."""
from __future__ import annotations

import secrets
from collections.abc import Iterable
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Address, Conflict, Context, NotFound, new_id, types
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
           handle: str = "", roles: Iterable[str] = (), max_uses: int | None = 1, days: int | None = None
           ) -> tuple[Invitation, str]:
    """Make an invitation; returns it and its code. An email invitation's code goes by email. A person may be named
    by their id or their handle; they find the invitation among their own, so need no code."""
    s = store()
    with refusals():
        if type == ACTOR and invitee is None and handle.strip():
            held = identity.holder_of(handle.strip().lstrip("@").lower())
            if held is None or held.kind not in types.kinds("person"):
                raise Rejected("handle", "unknown")
            invitee = held.id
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
            if found is None or found.kind not in types.kinds("person"):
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
    # By email, or to the email address a person invited by their account proved: so they learn of it
    to = [email] if type == EMAIL else identity.verified_emails(invitee)[:1] if type == ACTOR and invitee else []
    if to:
        data = {"name": container.display_name or container.name, "code": code, "container": str(container.id),
                "days": max(1, lifetime.days), "link": join_link(container, code), "inviter": _inviter(ctx),
                "roles": ", ".join(role_words(roles))}
        for address in to:
            send(ctx, Address("email", address), "container.invitation", data, sensitive=True)
    return inv, code


def join_link(container: Container, code: str) -> str:
    """The address that opens an invitation, from the setting container.invitation.link; empty when unset."""
    pattern = setting("container.invitation.link", container) or ""
    if not pattern:  # a place standing on its own: the platform's link
        roots = store().containers.roots()
        if roots and roots[0].id != container.path[0]:
            pattern = setting("container.invitation.link", roots[0]) or ""
    return pattern.replace("{code}", code) if pattern.startswith("https://") and "{code}" in pattern else ""


def role_words(roles: Iterable[str]) -> list[str]:
    """Role codes as words for people: ``place_admin`` -> ``Place admin``."""
    return [r.replace("_", " ").replace(".", " ").strip().capitalize() for r in roles if r]


def _inviter(ctx: Context) -> str:
    if ctx.actor is None or ctx.actor.system or ctx.actor.anonymous:
        return ""
    found = identity.actor(ctx.actor.id)
    return found.display_name if found is not None else ""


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
    return _use(ctx, container, by_code(ctx, code))


def for_me(ctx: Context, limit: int = 100) -> list[tuple[Invitation, Container]]:
    """The open invitations made for the caller: to them by name, or to one of their verified emails."""
    s = store()
    found = s.invitations.for_person(ctx.actor.id, identity.verified_emails(ctx.actor.id), limit)
    found = [i for i in found if status_of(i) == PENDING]
    places = {c.id: c for c in s.containers.many(list({i.container_id for i in found}))}
    return [(i, places[i.container_id]) for i in found
            if i.container_id in places and places[i.container_id].active]


def _mine(ctx: Context, invitation_id: UUID) -> Invitation:
    inv = store().invitations.get(invitation_id)
    if inv is None or inv.type == LINK:
        raise NotFound(code="invitation_not_found")
    emails = identity.verified_emails(ctx.actor.id) if inv.type == EMAIL else []
    refusal = rules.invitation_refusal(inv, ctx.actor.id, emails, now())
    if refusal == "invitation_for_someone_else":
        raise NotFound(code="invitation_not_found")
    if refusal is not None:
        raise _blocked(refusal)
    return inv


def respond(ctx: Context, invitation_id: UUID, *, accept: bool) -> tuple[Invitation, Container]:
    """Say yes or no to an invitation made for the caller, from anywhere: no code needed."""
    from .containers import get

    inv = _mine(ctx, invitation_id)
    container = get(inv.container_id)
    if accept:
        _use(ctx, container, inv)
    else:
        inv.status, inv.closed_at = DECLINED, now()
        store().invitations.save(inv)
    return inv, container


def _use(ctx: Context, container: Container, inv: Invitation) -> Any:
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
