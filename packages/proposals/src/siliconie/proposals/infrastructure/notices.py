"""Telling people about proposals through notifications: those who can accept them when one is sent, and the author
how it went. Types start with ``proposals.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from siliconie.kernel import ActorRef, Context, allowed, on
from siliconie.kernel.isolation import system_context

from siliconie.container.interface import api as containers
from siliconie.notifications.interface import api as notifications
from siliconie.versions.interface import api as versions

from ..application.ports import store
from ..domain import entities as e

ACCEPT = "proposals.accept"


def _acceptors(there: Any) -> list[Any]:
    place = there.container
    reach = place.path[place.path.index(place.boundary):]
    members = dict.fromkeys(p for x in reach for p in containers.member_ids(x))
    # Whether they hold the permission, not whether they are signed in with a second factor at this moment.
    return [p for p in members
            if allowed(Context(actor=ActorRef(p, "person", assurance=2), container=place,
                               request_id=there.request_id, now=there.now), ACCEPT)]


@on("proposals.proposal.changed")
def changed(ctx: Context, event: Any) -> None:
    p = store().proposals.get(event.proposal)
    if p is None or p.status != event.status:
        return  # it moved on before this was heard
    titles = {"returned": _("Changes asked for: %(title)s"), "accepted": _("Accepted: %(title)s"),
              "partly": _("Accepted in part: %(title)s"), "refused": _("Not accepted: %(title)s"),
              "replaced": _("Replaced by another proposal: %(title)s")}
    with system_context(p.container_id) as there:
        if event.what == "sent":
            kind = versions.kind(p.kind)
            if kind is None or kind["managed"]:
                return  # its own package knows who to tell
            who, title, body = _acceptors(there), _("New proposal: %(title)s"), p.description
        elif event.what in titles:
            who, title, body = [p.author_id], titles[event.what], _said(p, event.what)
        else:
            return
        who = [x for x in who if x is not None and x != event.by]
        if who:
            notifications.notify(there, who, f"proposals.{event.what}", title % {"title": f"#{p.number} {p.title}"},
                                 body=body[:500], link=f"/proposals/{p.id}", container=p.container_id)


def _said(p: e.Proposal, what: str) -> str:
    if what == "returned":
        return next((r.note for r in reversed(store().reviews.of(p.id)) if r.verdict == e.CHANGES), "")
    if what == "partly":
        return next((x.note for x in reversed(store().acceptances.of(p.id))), "")
    return p.note


PLUGINS: list[Any] = []
LISTENERS = [changed]
