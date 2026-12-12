"""The live connection. A person connects with the session the apps already hold (the httpOnly session cookie,
or an ``Authorization: Bearer`` header from a native app), listens on their own group, and hears every push for
them. Pinging every half minute keeps the connection and checks the session is still good."""
from __future__ import annotations

from http.cookies import SimpleCookie
from typing import Any

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from siliconie.kernel import ActorRef, Credentials, KernelError
from siliconie.kernel.pipeline import authenticate

from siliconie.http.interface.api import SESSION_COOKIE

from ..domain import rules

SIGNED_OUT = 4401  # close code: the connection has no good session


def credentials(scope: dict[str, Any]) -> Credentials:
    headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
    values = {"user-agent": headers.get("user-agent", "")}
    if headers.get("authorization"):
        values["authorization"] = headers["authorization"]
    else:
        jar = SimpleCookie()
        jar.load(headers.get("cookie", ""))
        if SESSION_COOKIE in jar:
            values["authorization"] = f"Bearer {jar[SESSION_COOKIE].value}"
    client = scope.get("client") or ("", 0)
    return Credentials(values, str(client[0] or ""))


def who(scope: dict[str, Any]) -> ActorRef | None:
    try:
        actor = authenticate(credentials(scope))
    except KernelError:  # a session that ended or was never good
        return None
    return None if actor.id is None or actor.kind == "system" else actor


class Live(AsyncJsonWebsocketConsumer):
    person = None
    group = ""

    async def connect(self) -> None:
        actor = await database_sync_to_async(who)(self.scope)
        if actor is None:
            await self.close(code=SIGNED_OUT)
            return
        self.person, self.group = actor.id, rules.group_of(actor.id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.send_json({"type": "ready"})

    async def disconnect(self, code: int) -> None:
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive_json(self, content: Any, **kwargs: Any) -> None:
        if not isinstance(content, dict) or content.get("type") != "ping":
            return
        actor = await database_sync_to_async(who)(self.scope)
        if actor is None or actor.id != self.person:
            await self.close(code=SIGNED_OUT)
            return
        await self.send_json({"type": "pong"})

    async def realtime_push(self, event: dict[str, Any]) -> None:
        await self.send_json({"type": "push", "kind": event["kind"], "data": event["data"]})
