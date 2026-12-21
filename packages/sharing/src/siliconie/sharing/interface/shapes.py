"""How shares are shown to those who look after them. The token is never among it."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..domain import entities as e


def share(x: e.Share, now: datetime, told: dict[tuple[str, str], dict[str, Any]] | None = None) -> dict[str, Any]:
    thing = (told or {}).get((x.subject_type, x.subject_id), {})
    return {"id": x.id, "place": x.container_id, "thing": {**thing, "type": x.subject_type, "id": x.subject_id},
            "options": x.options, "note": x.note, "sign_in": x.sign_in, "status": x.status(now),
            "ends_at": x.ends_at, "opens": x.opens, "opened_at": x.opened_at, "created_by": x.created_by,
            "created_at": x.created_at, "revoked_by": x.revoked_by, "revoked_at": x.revoked_at}
