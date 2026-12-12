# siliconie-realtime

Live WebSocket connections. When something happens that concerns people (a new message, a
notification), it reaches every connection they have open at once, through
[Django Channels](https://channels.readthedocs.io/) and, in production, Redis.

Packages do not import realtime. They call the kernel's `push` after a change, and realtime, when
installed, delivers it; without it nothing is pushed and apps keep reading as before:

```python
from siliconie.kernel import push

push(people, "thread.message", {"thread": str(thread.id), "seq": message.seq})
```

A push says what changed, never the thing itself: it is small (16 KB at most), carries nothing
secret, and is sent once the transaction commits. Apps read the details through operations, where
permissions are checked.

## Serving it

Realtime needs an ASGI server (Daphne or Uvicorn) and a channel layer:

```python
# settings.py
INSTALLED_APPS = [..., "siliconie.realtime"]
ASGI_APPLICATION = "myapp.asgi.application"
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer",
                              "CONFIG": {"hosts": ["redis://127.0.0.1:6379/0"]}}}
# One process in development, no Redis: {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# asgi.py
from siliconie.realtime.asgi import application
application = application()
```

## The connection

Open `wss://<host>/ws/v1/`. Browsers sign in with the session cookie the apps already use; native
apps send `Authorization: Bearer <token>` (and an `Origin` from `ALLOWED_HOSTS`). Pages from other
hosts are refused, and a connection without a good session is closed with code 4401.

| Direction | Message |
| --- | --- |
| server → app | `{"type": "ready"}` once connected |
| app → server | `{"type": "ping"}` about every 30 seconds: keeps it open and checks the session |
| server → app | `{"type": "pong"}`, or close 4401 when the session has ended |
| server → app | `{"type": "push", "kind": "thread.message", "data": {...}}` |

## Versions

`channels>=4.2.2,<5`, `channels_redis==4.3.0`, `redis>=5.3,<6`.
