"""What other packages use from service."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain.entities import SERVICE  # noqa: F401 - the actor type of a service account


def account(account_id: UUID) -> dict[str, Any] | None:
    """A service account: its ``id``, the ``container`` it belongs to, its ``name``, and whether it is ``active``
    (not disabled). None if there is none."""
    found = store().accounts.get(account_id)
    if found is None:
        return None
    return {"id": found.id, "container": found.container_id, "name": found.name, "active": found.active}
