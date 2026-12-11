"""Requests outside services send to ``/hooks/<name>``, such as a delivery receipt from an SMS provider.

The transport only checks the request's shape and size and finds the package that takes the hook; that package
checks the request itself (a signature, a shared secret) before it trusts anything in it. It runs as the system
actor in the platform's root container.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any, Callable
from uuid import UUID

from siliconie.kernel import Incoming, KernelError
from siliconie.kernel.contracts import receiver_for
from siliconie.kernel.isolation import system_context

log = logging.getLogger("siliconie.http")

HOOK = re.compile(r"^[a-z][a-z0-9_]{0,39}(\.[a-z][a-z0-9_]{0,39}){0,3}$")
MAX_BODY = 256 * 1024


def receive(name: str, method: str, body: bytes, headers: Mapping[str, str], query: Mapping[str, str],
            root: Callable[[], Any] | None) -> int:
    """Hand one request to the package that takes it. Answers an HTTP status."""
    if method != "POST":
        return 405
    if not HOOK.match(name):
        return 404
    if len(body) > MAX_BODY:
        return 413
    receiver = receiver_for(name)
    if receiver is None:
        return 404
    try:
        where = root() if root is not None else None
        with system_context(UUID(str(where)) if where else None) as ctx:
            return int(receiver.receive(ctx, Incoming(name, body, dict(headers), dict(query))))
    except KernelError as exc:
        return exc.status
    except Exception:
        log.exception("the hook %s failed", name)
        return 500
