"""A provider for development: writes each message to the log instead of sending it, for any channel. Choose it
with ``SILICONIE["plugins"]["notifications.provider"] = [..., "log"]``. It never writes a sign-in code."""
from __future__ import annotations

import logging
from typing import Any

from siliconie.kernel import new_id, plugin

from ..application.ports import Outgoing, Provider, Sent

log = logging.getLogger("siliconie.notifications")


@plugin("log", opt_in=True)
class LogProvider(Provider):
    channel = "*"
    label = "The log (development)"

    def send(self, ctx: Any, to: str, message: Outgoing) -> Sent:
        what = "a message with a code" if message.sensitive else message.subject
        log.info("%s by the log: %s", message.channel, what)
        return Sent(provider_id=str(new_id()))
