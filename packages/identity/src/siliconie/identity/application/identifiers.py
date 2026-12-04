"""Reading identifiers from input, and checking a code can be sent to them."""
from __future__ import annotations

from siliconie.kernel import ConfigurationError, Invalid
from siliconie.kernel.delivery import channel_for

from ..domain.identifiers import channel, normalise
from .ports import as_invalid


def parse(raw: str) -> tuple[str, str]:
    """``(kind, value)``, or Invalid."""
    with as_invalid():
        return normalise(raw)


def deliverable(kind: str) -> None:
    """Refuse an identifier nothing can send a code to, such as a phone number with no SMS channel installed."""
    try:
        channel_for(channel(kind))
    except ConfigurationError:
        raise Invalid(fields={"identifier": "channel_unavailable"}) from None
