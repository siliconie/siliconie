"""What other packages may call. Everything else in form is private to it."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store


def summary(form_id: UUID) -> dict[str, Any] | None:
    """A form's title, status and answer count, in the current container; None when there is no such form."""
    found = store().forms.get(form_id)
    if found is None:
        return None
    return {"id": found.id, "title": found.title, "status": found.status, "responses": found.responses}
