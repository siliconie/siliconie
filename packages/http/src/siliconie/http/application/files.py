"""File bytes at ``/files/<name>/<token>``: uploads (PUT) and downloads (GET) for a package that keeps files.

The link is the permission: the package that keeps the file hands out a signed, short-lived token, and checks it
when the bytes come or go. The transport only checks the shape of the request and finds that package.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from siliconie.kernel import Download, KernelError, Upload
from siliconie.kernel.contracts import transfer_for

log = logging.getLogger("siliconie.http")

NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
TOKEN = re.compile(r"^[A-Za-z0-9_\-.~]{16,1024}$")


def receive(name: str, token: str, method: str, stream: Any, length: int | None, content_type: str) -> int:
    """Hand an upload to the package that takes it. Answers an HTTP status."""
    if method not in ("PUT", "POST"):
        return 405
    if not (NAME.match(name) and TOKEN.match(token)):
        return 404
    transfer = transfer_for(name)
    if transfer is None:
        return 404
    try:
        return int(transfer.receive(Upload(name, token, stream, length, content_type)))
    except KernelError as exc:
        return exc.status
    except Exception:
        log.exception("an upload to %s failed", name)
        return 500


def send(name: str, token: str) -> Download | int:
    """The bytes a download link points at, or an HTTP status when there are none to send."""
    if not (NAME.match(name) and TOKEN.match(token)):
        return 404
    transfer = transfer_for(name)
    if transfer is None:
        return 404
    try:
        found = transfer.send(name, token)
    except KernelError as exc:
        return exc.status
    except Exception:
        log.exception("a download from %s failed", name)
        return 500
    return 404 if found is None else found
