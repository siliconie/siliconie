"""The ASGI application: HTTP through Django, WebSockets through realtime's consumer."""
from __future__ import annotations

from typing import Any

PATH = "ws/v1/"


def websocket_urlpatterns() -> list[Any]:
    from django.urls import path

    from .consumer import Live

    return [path(PATH, Live.as_asgi())]


def application(http: Any = None) -> Any:
    """HTTP through Django as before, WebSockets through realtime."""
    from django.core.asgi import get_asgi_application

    http = http or get_asgi_application()  # set Django up before importing anything that needs it
    from channels.routing import ProtocolTypeRouter, URLRouter
    from channels.security.websocket import AllowedHostsOriginValidator

    return ProtocolTypeRouter({
        "http": http,
        "websocket": AllowedHostsOriginValidator(URLRouter(websocket_urlpatterns())),
    })
