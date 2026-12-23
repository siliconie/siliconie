"""Telling people about engagement, through notifications: a target's owner when others react to, rate or share
it, a person when they are mentioned, and a reporter when their report is decided. Types start with
``engagement.``, so people can mute them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext as _

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, NotFound, on
from siliconie.notifications.interface import api as notifications

from ..application.ports import owner_of


def _about(ctx: Context, event: Any) -> dict[str, Any]:
    try:
        return dict(owner_of(event.target_type).about(ctx, event.target_id) or {})
    except NotFound:
        return {}
    except Exception:  # a notice must never fail what was done
        return {}


def _name(person: UUID) -> str:
    found = identity.actor(person)
    return found.display_name if found is not None else _("Someone")


def _title(about: dict[str, Any]) -> str:
    return str(about.get("title") or _("your post"))


def _owner_told(ctx: Context, event: Any, kind: str, title: str, body: str) -> None:
    about = _about(ctx, event)
    owner = about.get("owner")
    if not owner or str(owner) == str(event.person):
        return
    notifications.notify(ctx, [UUID(str(owner))], f"engagement.{kind}", title, body=body,
                         link=str(about.get("link") or ""), container=event.container)


@on("engagement.reaction.added")
def reacted(ctx: Context, event: Any) -> None:
    if event.replaced:
        return  # switching reactions tells nobody twice
    about = _about(ctx, event)
    what = event.value if event.kind == "emoji" else _("a sticker")
    _owner_told(ctx, event, "reaction", _("New reaction"), _("%(name)s reacted %(what)s to %(title)s.") % {
        "name": _name(event.person), "what": what, "title": _title(about)})


@on("engagement.rating.set")
def rated(ctx: Context, event: Any) -> None:
    if event.previous:
        return
    about = _about(ctx, event)
    _owner_told(ctx, event, "rating", _("New rating"), _("%(name)s rated %(title)s %(value)s.") % {
        "name": _name(event.person), "title": _title(about), "value": event.value})


@on("engagement.rating.replied")
def rating_replied(ctx: Context, event: Any) -> None:
    about = _about(ctx, event)
    notifications.notify(ctx, [event.person], "engagement.reply", _("Your rating got a reply"),
                         body=_("About %(title)s.") % {"title": _title(about)}, link=str(about.get("link") or ""),
                         container=event.container)


@on("engagement.shared")
def shared(ctx: Context, event: Any) -> None:
    about = _about(ctx, event)
    _owner_told(ctx, event, "share", _("Shared"), _("%(name)s shared %(title)s.") % {
        "name": _name(event.person), "title": _title(about)})


@on("engagement.mentioned")
def mentioned(ctx: Context, event: Any) -> None:
    about = _about(ctx, event)
    notifications.notify(ctx, [event.mentioned], "engagement.mention", _("You were mentioned"),
                         body=_("%(name)s mentioned you in %(title)s.") % {
                             "name": _name(event.person), "title": str(about.get("title") or _("a message"))},
                         link=str(about.get("link") or ""), container=event.container)


@on("engagement.report.decided")
def decided(ctx: Context, event: Any) -> None:
    if event.status == "under_review":
        body = _("Your report is being looked at.")
    elif event.status == "resolved":
        body = _("Your report was looked at, and something was done about it. Thank you.")
    else:
        body = _("Your report was looked at, and nothing needed to be done.")
    note = str(getattr(event, "note", "") or "").strip()
    if note:
        body = f"{body}\n\n{note}"
    notifications.notify(ctx, [event.reporter], "engagement.report", _("Your report"), body=body,
                         container=event.container)


LISTENERS = [reacted, rated, rating_replied, shared, mentioned, decided]
