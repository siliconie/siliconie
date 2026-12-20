"""Files in items' fields, kept through storage where it is installed."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound, plugin

from siliconie.storage.interface import api as storage

from ..application.ports import Files

FILE = "versions.file"  # the purpose in storage


@plugin("storage")
class ThroughStorage(Files):
    def start(self, ctx: Context, name: str, content_type: str, size: int) -> dict[str, Any]:
        made, upload = storage.start(ctx, name, content_type, size, purpose=FILE, person=ctx.actor.id)
        return {"file": made, "upload": upload}

    def _file(self, ctx: Context, file_id: str) -> dict[str, Any] | None:
        found = storage.file(ctx, UUID(file_id))
        return found if found is not None and found["purpose"] == FILE else None

    def ready(self, ctx: Context, file_id: str) -> bool:
        found = self._file(ctx, file_id)
        if found is None:
            return False
        if found["status"] != "ready":
            try:
                storage.finish(ctx, found["id"])
            except Invalid:
                return False
        return True

    def link(self, ctx: Context, file_id: str) -> dict[str, Any]:
        found = self._file(ctx, file_id)
        if found is None:
            raise NotFound(code="no_such_version_file")
        return {"name": found["name"], "content_type": found["content_type"], **storage.link(ctx, found["id"])}

    def copy(self, ctx: Context, file_id: str, there: Context) -> str:
        if self._file(ctx, file_id) is None:
            raise NotFound(code="no_such_version_file")
        return str(storage.copy(ctx, UUID(file_id), there, purpose=FILE, person=there.actor.id)["id"])

    def remove(self, ctx: Context, file_id: str) -> None:
        if self._file(ctx, file_id) is not None:
            storage.delete(ctx, UUID(file_id))


PLUGINS = [ThroughStorage]
