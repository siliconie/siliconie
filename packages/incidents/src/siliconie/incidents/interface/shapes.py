"""How incidents are shown in answers. Whoever reported one sees what happened and how it stands, not the
investigation or the authorities' reference."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e
from ..domain import rules


def incident(i: e.Incident, *, full: bool = True) -> dict[str, Any]:
    out = {"id": i.id, "number": i.number, "kind": i.kind, "severity": i.severity, "happened_at": i.happened_at,
           "location": i.location, "description": i.description, "immediate_action": i.immediate_action,
           "about": i.about, "status": i.status, "reported_at": i.reported_at, "closed_at": i.closed_at}
    if full:
        out |= {"people": i.people, "photos": i.photos, "days_lost": rules.lost_time(i),
                "reported_by": i.reported_by, "lead": i.lead_id, "findings": i.findings,
                "root_cause": i.root_cause, "causes": i.causes, "actions": i.actions,
                "actions_open": sum(1 for a in i.actions if not a["done_at"]), "reportable": i.reportable,
                "authority": i.authority, "authority_reference": i.authority_reference,
                "authority_reported_on": i.authority_reported_on, "closed_by": i.closed_by}
    return out
