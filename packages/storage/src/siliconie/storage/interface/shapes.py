"""How storage's records are shown in answers. Never where the bytes are kept."""
from __future__ import annotations

from typing import Any

from ..domain.entities import File


def file(f: File) -> dict[str, Any]:
    return {"id": f.id, "name": f.name, "content_type": f.content_type, "size": f.size, "status": f.status,
            "purpose": f.purpose, "container": f.container_id, "created_by": f.created_by,
            "created_at": f.created_at, "stored_at": f.stored_at}


def managed(f: File) -> dict[str, Any]:
    """For a place's managers: which provider holds it as well."""
    return {**file(f), "provider": f.provider}
