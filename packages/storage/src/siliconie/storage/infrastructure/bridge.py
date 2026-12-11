"""Storage's plug-in into the kernel: the bytes of uploads and downloads at ``/files/storage/<token>``."""
from __future__ import annotations

from siliconie.kernel import Download, Transfer, Upload, plugin

from ..application import files


@plugin("storage", default=True)
class Links(Transfer):
    prefix = "storage"

    def receive(self, upload: Upload) -> int:
        return files.receive(upload)

    def send(self, name: str, token: str) -> Download | None:
        return files.send(token)
