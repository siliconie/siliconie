"""Keeping roles in step with membership (D15)."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, NotFound, on
from siliconie.kernel.settings import resolve

from . import assignments, entitlements, ownership, roles
from .ports import changed, ref


@on("container.created")
def created(ctx: Context, event: Any) -> None:
    if event.entitlements:
        entitlements.put(None, event.container, event.entitlements)


@on("container.member.joined")
def joined(ctx: Context, event: Any) -> None:
    changed()  # a member opens the place even when none of the roles is offered here
    where = ref(event.container)
    codes = list(event.roles) or list(resolve("container.member.roles", where) or [])
    for code in codes:
        try:
            role = roles.by_code(code, where)
        except NotFound:  # a role nobody offers here is skipped, not a reason to lose the membership
            continue
        assignments.grant(ctx, event.member, where, role, origin=event.origin)


@on("container.member.suspended")
def suspended(ctx: Context, event: Any) -> None:
    assignments.follow(ctx, event.container, event.member, "suspend")


@on("container.member.restored")
def restored(ctx: Context, event: Any) -> None:
    assignments.follow(ctx, event.container, event.member, "restore")


@on("container.member.left")
def left(ctx: Context, event: Any) -> None:
    assignments.follow(ctx, event.container, event.member, "end")
    ownership.departed(ctx, event.container, event.member)


@on("container.member.removed")
def removed(ctx: Context, event: Any) -> None:
    assignments.follow(ctx, event.container, event.member, "end")
    ownership.departed(ctx, event.container, event.member)


@on("identity.account.closed")
def account_closed(ctx: Context, event: Any) -> None:
    assignments.end_all(event.person)
    ownership.account_closed(event.person)


LISTENERS = [created, joined, suspended, restored, left, removed, account_closed]
