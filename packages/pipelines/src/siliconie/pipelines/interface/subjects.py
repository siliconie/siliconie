"""For a package whose records pipeline cards can be about, such as contacts or candidates: plug in a ``Subject``.

    from siliconie.kernel import plugin
    from siliconie.pipelines.interface.subjects import Subject

    @plugin("contact_pipelines")
    class Contacts(Subject):
        type = "contact"

        def place(self, ctx, subject_id): ...   # the place that keeps it, or None
        def title(self, ctx, subject_id): ...   # its name, for boards
        def link(self, ctx, subject_id): ...    # where it is seen

and say so in your manifest: ``Integration("pipelines", "<your module>", implements={"contact":
["pipelines.subject"]})``. When one of your records becomes another, as merged contacts do, call
``siliconie.pipelines.interface.api.move_subject``.
"""
from ..application.ports import Subject

__all__ = ["Subject"]
