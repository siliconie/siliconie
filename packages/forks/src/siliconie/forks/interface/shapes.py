"""How forks' records are shown."""
from __future__ import annotations

from typing import Any

from siliconie.versions.interface import api as versions

from ..application import offering
from ..application.ports import store
from ..domain import entities as e
from ..domain.licences import LICENCES, Licence


def licence(x: Licence) -> dict[str, Any]:
    return {"key": x.key, "name": x.name, "url": x.url, "change": x.change, "credit": x.credit, "alike": x.alike,
            "trade": x.trade}


def offer(x: e.Offer) -> dict[str, Any]:
    return {"repository": x.repository_id, "who": x.who, "licence": licence(LICENCES[x.licence]), "note": x.note,
            "attribution": x.attribution, "returns": x.returns, "copies": store().forks.copies(x.repository_id),
            "updated_at": x.updated_at}


def original(x: offering.Original) -> dict[str, Any]:
    """What somebody sees before they copy it."""
    repo = x.repository
    head = versions.tree(x.there, repo["id"])
    came = store().forks.get(repo["id"])
    return {"repository": repo["id"], "title": repo["title"], "description": repo["description"],
            "kind": repo["kind"], "place": x.there.container.id, "licence": licence(LICENCES[x.offer.licence]),
            "note": x.offer.note, "attribution": x.offer.attribution, "returns": x.here or x.offer.returns,
            "revision": head["revision"]["number"] if head["revision"] else None, "items": len(head["items"]),
            "credits": credits(came) if came else []}


def credits(x: e.Fork) -> list[dict[str, Any]]:
    """Whose work a copy stands on, the nearest first."""
    return [{**{k: c[k] for k in ("repository", "title", "revision", "number", "note", "attribution")},
             "licence": licence(LICENCES[c["licence"]])} for c in x.credits]


def fork(x: e.Fork) -> dict[str, Any]:
    return {"repository": x.id, "original": x.origin_id, "original_place": x.origin_place, "branch": x.branch_id,
            "credits": credits(x), "created_by": x.created_by, "created_at": x.created_at}


def full(x: e.Fork) -> dict[str, Any]:
    last = store().imports.of(x.id)[0]
    return {**fork(x), "fetched": {"revision": last.theirs, "number": last.number, "at": last.created_at}}


def sent(x: e.Sent, p: dict[str, Any] | None) -> dict[str, Any]:
    """What the people of the copy's place see of the proposal: how it stands and what was said, not by whom."""
    return {"id": x.id, "proposal": x.proposal_id, "person": x.person_id, "revision": x.ours, "at": x.created_at,
            "number": p and p["number"], "title": p["title"] if p else "", "status": p["status"] if p else "gone",
            "note": p["note"] if p else "",
            "reviews": [{k: r[k] for k in ("verdict", "note", "at", "stands")} for r in p["reviews"]] if p else []}
