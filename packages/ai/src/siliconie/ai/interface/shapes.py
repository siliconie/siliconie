"""How ai's records are shown in answers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def draft(d: e.Draft) -> dict[str, Any]:
    return {"id": d.id, "task": d.task, "label": e.LABEL, "instruction": d.instruction, "output": d.output,
            "status": d.status, "error": d.error, "provider": d.provider, "model": d.model,
            "subject_kind": d.subject_kind, "subject_id": d.subject_id, "created_at": d.created_at,
            "applied_at": d.applied_at}


def used(d: e.Draft) -> dict[str, Any]:
    """For staff looking at usage: what was asked and by whom, never the text or the answer."""
    return {"id": d.id, "task": d.task, "person": d.person_id, "status": d.status, "error": d.error,
            "provider": d.provider, "model": d.model, "input_chars": d.input_chars, "tokens_in": d.tokens_in,
            "tokens_out": d.tokens_out, "subject_kind": d.subject_kind, "created_at": d.created_at}


def consent(c: e.Consent | None) -> dict[str, Any]:
    return {"agreed": bool(c and c.active), "granted_at": c.granted_at if c and c.active else None,
            "revoked_at": c.revoked_at if c else None}
