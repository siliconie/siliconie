"""How authority's records are shown in answers."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..domain.entities import Assignment, Crossing, Link, Relationship, Role


def role(r: Role) -> dict[str, Any]:
    return {"id": r.id, "code": r.code, "label": r.label, "audience": r.audience, "container": r.container_id,
            "permissions": sorted(r.grants()), "suggested_permissions": sorted(r.permissions) if r.suggested else [],
            "added_permissions": sorted(r.added_permissions), "wildcard": r.wildcard,
            "crosses_boundaries": r.crosses_boundaries, "platform": r.platform, "retired": r.retired}


def assignment(a: Assignment, roles: dict | None = None) -> dict[str, Any]:
    found = (roles or {}).get(a.role_id)
    return {"id": a.id, "person": a.person_id, "container": a.container_id, "role": a.role_id,
            "role_code": found.code if found else "", "status": a.status, "effective_from": a.effective_from,
            "effective_until": a.effective_until, "origin": a.origin, "assigned_by": a.assigned_by,
            "reason": a.reason, "created_at": a.created_at}


def relationship(r: Relationship) -> dict[str, Any]:
    return {"resource": r.resource, "id": r.resource_id, "container": r.container_id, "owner": r.owner_id,
            "status": r.status, "previous_owner": r.previous_owner_id, "orphaned_at": r.orphaned_at,
            "parent": {"resource": r.parent_resource, "id": r.parent_id} if r.parent else None,
            "changed_at": r.changed_at}


def link(x: Link) -> dict[str, Any]:
    return {"id": x.id, "relation": x.relation, "kind": x.subject_kind, "subject": x.subject_id,
            "created_by": x.created_by, "created_at": x.created_at}


def crossing(c: Crossing, at: datetime, names: dict | None = None) -> dict[str, Any]:
    who = (names or {}).get(c.person_id)
    return {"id": c.id, "person": c.person_id, "name": getattr(who, "display_name", "") if who else "",
            "container": c.container_id,
            "reason": c.reason, "opened_at": c.opened_at, "until": c.until, "closed_at": c.closed_at,
            "open": c.is_open(at)}
