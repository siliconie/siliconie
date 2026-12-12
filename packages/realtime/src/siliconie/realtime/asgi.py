"""Serve live connections next to the HTTP API. In an app's ``asgi.py``:

    from siliconie.realtime.asgi import application
    application = application()

Connections open at ``/ws/v1/``. Only pages from the app's own ``ALLOWED_HOSTS`` may open one."""
from .infrastructure.asgi import PATH, application, websocket_urlpatterns  # noqa: F401
