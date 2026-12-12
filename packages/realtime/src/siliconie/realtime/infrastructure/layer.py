"""Realtime on Django Channels: the channel layer it sends through, and the kernel's push contract."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Mapping
from uuid import UUID

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from siliconie.kernel import plugin
from siliconie.kernel.contracts import Push

from ..application import pushing
from ..application.ports import Layer


@plugin("channels", default=True)
class ChannelsLayer(Layer):
    """The layer set in ``CHANNEL_LAYERS``: channels_redis in production, so every server hears every push."""

    def send(self, group: str, message: dict[str, Any]) -> None:
        found = get_channel_layer()
        if found is None:  # no CHANNEL_LAYERS: nobody can be listening
            return
        async_to_sync(found.group_send)(group, message)


@plugin("realtime")
class LivePush(Push):
    """Kernel pushes go to the people's live connections."""

    def push(self, people: Iterable[UUID], kind: str, data: Mapping[str, Any]) -> None:
        pushing.push(people, kind, data)
