"""For a package whose records need skills, such as positions, job openings or projects: plug in a ``Target``.

    from siliconie.kernel import plugin
    from siliconie.skills.interface.targets import Target

    @plugin("position_skills")
    class Positions(Target):
        type = "position"

        def place(self, ctx, target_id): ...   # the place that keeps it, or None
        def title(self, ctx, target_id): ...   # its name
        def link(self, ctx, target_id): ...    # where it is seen

and say so in your manifest: ``Integration("skills", "<your module>", implements={"position":
["skills.target"]})``.
"""
from ..application.ports import Target

__all__ = ["Target"]
