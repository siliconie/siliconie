"""How container's records are shown in answers."""
from __future__ import annotations

from typing import Any

from ..application import kinds
from ..application.invitations import status_of
from ..domain.entities import Build, BuildNote, Container, Invitation, JoinRequest, Kind, Membership


def container(c: Container) -> dict[str, Any]:
    return {"id": c.id, "kind": c.kind, "slug": c.slug, "name": c.name, "display_name": c.display_name,
            "description": c.description, "visibility": c.visibility, "status": c.status, "parent": c.parent_id,
            "path": list(c.path), "avatar": c.avatar_file_id, "actor": c.actor_id, "metadata": c.metadata,
            "origin": {"type": c.origin_type, "id": c.origin_id, "version": c.origin_version},
            "created_at": c.created_at, "version": c.version, "details": kinds.describe(c)}


def brief(c: Container) -> dict[str, Any]:
    return {"id": c.id, "kind": c.kind, "slug": c.slug, "name": c.name, "display_name": c.display_name,
            "visibility": c.visibility, "status": c.status, "parent": c.parent_id}


def kind(k: Kind) -> dict[str, Any]:
    return {"code": k.code, "name": k.name, "parent": k.parent, "abstract": k.abstract,
            "can_be_root": k.can_be_root, "parents": k.parents, "isolates": k.isolates, "defaults": k.defaults,
            "status": k.status, "package": k.package, "type": kinds.type_of(k.code)}


def membership(m: Membership) -> dict[str, Any]:
    return {"id": m.id, "container": m.container_id, "member": m.member_id, "member_kind": m.member_kind,
            "status": m.status, "origin": m.origin, "joined_at": m.joined_at, "ended_at": m.ended_at}


def invitation(i: Invitation, *, email: bool = True) -> dict[str, Any]:
    return {"id": i.id, "type": i.type, "roles": i.roles, "email": i.email if email else "",
            "invitee": i.invitee_id, "status": status_of(i), "uses": i.uses, "max_uses": i.max_uses,
            "expires_at": i.expires_at, "created_at": i.created_at}


def join_request(r: JoinRequest) -> dict[str, Any]:
    return {"id": r.id, "person": r.person_id, "status": r.status, "note": r.note, "created_at": r.created_at,
            "decided_at": r.decided_at}


def build(b: Build, template: Any = None) -> dict[str, Any]:
    out = {"id": b.id, "template": b.template_id, "person": b.person_id, "name": b.name, "parent": b.parent_id,
           "status": b.status, "container": b.container_id, "note": b.note, "created_at": b.created_at,
           "decided_at": b.decided_at}
    if template is not None:
        out["template_code"], out["template_name"] = template.code, template.name
    return out


def build_note(n: BuildNote) -> dict[str, Any]:
    return {"action": n.action, "person": n.person_id, "note": n.note, "at": n.created_at}


def build_detail(b: Build, template: Any, notes: list[BuildNote], evidence: list[dict[str, Any]]
                 ) -> dict[str, Any]:
    """A build with its review history and what met the template's requirements, such as an application form's
    answers."""
    return {**build(b, template), "history": [build_note(n) for n in notes], "evidence": evidence}
