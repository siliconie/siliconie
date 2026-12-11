"""For packages that keep file bytes: implement ``Provider`` and register it as a plug-in.

    from siliconie.kernel import plugin
    from siliconie.storage.interface.providers import Missing, NotSetUp, Provider, Stored

    @plugin("my_store")
    class MyStore(Provider):
        label = "My store"
        regions = ("EU",)

        def ready(self, ctx):
            return bool(ctx.settings("my_store.bucket"))

        def put(self, ctx, key, stream, content_type, max_bytes):
            ...  # keep the bytes, all or nothing; raise TooLarge past max_bytes
            return Stored(size=written, sha256=digest)

        def open(self, ctx, key): ...    # raise Missing when there is nothing
        def size(self, ctx, key): ...    # None when there is nothing
        def delete(self, ctx, key): ...

List the class in your manifest's ``plugins``, with the settings and secrets it reads.
"""
from ..application.ports import Direct, Missing, NotSetUp, Provider, Stored, TooLarge

__all__ = ["Direct", "Missing", "NotSetUp", "Provider", "Stored", "TooLarge"]
