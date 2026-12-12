"""Realtime's manifest: live WebSocket connections that deliver the kernel's pushes."""
from siliconie.kernel import Manifest

from . import __version__
from .application.ports import Layer
from .infrastructure.layer import ChannelsLayer, LivePush
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="realtime",
    summary="Live WebSocket connections: what happens reaches the people it concerns at once, through Channels.",
    tier="supporting",
    categories=["communication.notifications"],
    tags=["websockets", "live", "channels", "redis", "push"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.1,<0.4", "http": ">=0.1,<0.2"},
    contracts=[Layer],
    plugins=[ChannelsLayer, LivePush],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
)
