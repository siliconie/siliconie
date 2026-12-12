"""Push to people: one envelope to each person's group, where every connection they have open hears it."""
from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any, Mapping
from uuid import UUID

from ..domain import rules
from .ports import layer

log = logging.getLogger("siliconie.realtime")

HANDLER = "realtime.push"  # the consumer method Channels calls: realtime_push


def push(people: Iterable[UUID], kind: str, data: Mapping[str, Any]) -> int:
    """Answer how many people it was sent to. A push that breaks the rules is logged and dropped."""
    try:
        body = rules.envelope(kind, data)
    except rules.Unpushable:
        log.exception("not pushing %s", kind)
        return 0
    sent = 0
    for person in dict.fromkeys(people):
        layer().send(rules.group_of(person), {"type": HANDLER, **body})
        sent += 1
    return sent
