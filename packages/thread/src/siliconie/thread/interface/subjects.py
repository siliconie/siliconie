"""For a package whose things people talk about, such as build requests: plug in a ``Subject``.

    from siliconie.kernel import plugin
    from siliconie.thread.interface.subjects import Subject

    @plugin("build_request")
    class BuildRequests(Subject):
        type = "container.build"

        def place(self, ctx, subject_id): ...          # the place the thread belongs in, or None
        def can_take_part(self, ctx, subject_id): ...  # the person who asked, and staff who review builds
        def can_moderate(self, ctx, subject_id): ...   # staff
        def people(self, ctx, subject_id): ...         # in it from the start: the person who asked
        def title(self, ctx, subject_id): ...
        def link(self, ctx, subject_id): ...

The thread is made the first time someone who takes part opens it (``thread.subject.open``), or when your package
posts a note in it (``siliconie.thread.interface.api.note``).
"""
from ..application.ports import Subject

__all__ = ["Subject"]
