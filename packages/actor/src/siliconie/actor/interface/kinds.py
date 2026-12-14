"""For a package that adds a kind of actor: declare ``TypeSpec("<kind>", extends="actor", parent_version=1)`` and
plug in an ``ActorKind`` serving it, then run ``ActorConformance`` in its tests.

    from siliconie.kernel import plugin
    from siliconie.actor.interface.kinds import ActorKind

    @plugin("device")
    class DeviceKind(ActorKind):
        type = "device"

        def can_sign_in(self): return True     # it proves itself (a key), not through people acting for it
        def on_create(self, ctx, actor, data): ...  # keep the kind's own part of a new actor
        def describe(self, ids): ...           # its part of how each actor is shown

Every hook has a default; see ``ActorKind``.
"""
from ..application.kinds import ActorKind

__all__ = ["ActorKind"]
