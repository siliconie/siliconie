"""Files on this server's disk, under the folder in ``SILICONIE_LOCAL_DISK["root"]``.

    # settings.py
    SILICONIE_LOCAL_DISK = {"root": BASE_DIR / "files"}

Only whoever runs the server chooses the folder; places cannot. Without it the provider is not ready.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, BinaryIO

from django.conf import settings

from siliconie.kernel import new_id, plugin

from siliconie.storage.interface.providers import Missing, NotSetUp, Provider, Stored, TooLarge

from ..domain.rules import path_for

CHUNK = 1024 * 1024


def root() -> Path | None:
    value = (getattr(settings, "SILICONIE_LOCAL_DISK", {}) or {}).get("root")
    return Path(value) if value else None


@plugin("local_disk")
class LocalDisk(Provider):
    label = "This server's disk"

    def _path(self, key: str) -> Path:
        base = root()
        if base is None:
            raise NotSetUp()
        return path_for(base, key)

    def ready(self, ctx: Any) -> bool:
        base = root()
        return base is not None and (base.is_dir() or not base.exists())

    def put(self, ctx: Any, key: str, stream: BinaryIO, content_type: str, max_bytes: int) -> Stored:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.{new_id().hex}.part")
        digest, size = hashlib.sha256(), 0
        try:
            with open(part, "wb") as out:
                while chunk := stream.read(CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise TooLarge()
                    digest.update(chunk)
                    out.write(chunk)
            os.replace(part, path)
        finally:
            if part.exists():
                part.unlink()
        return Stored(size=size, sha256=digest.hexdigest())

    def open(self, ctx: Any, key: str) -> BinaryIO:
        try:
            return open(self._path(key), "rb")
        except FileNotFoundError:
            raise Missing() from None

    def size(self, ctx: Any, key: str) -> int | None:
        try:
            return self._path(key).stat().st_size
        except FileNotFoundError:
            return None

    def delete(self, ctx: Any, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
