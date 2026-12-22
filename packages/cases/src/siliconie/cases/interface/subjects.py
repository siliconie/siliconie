"""For a package whose records cases can be about, such as contacts, orders or employees: plug in a ``Subject``.

    from siliconie.kernel import plugin
    from siliconie.cases.interface.subjects import Subject

    @plugin("contact_cases")
    class Contacts(Subject):
        type = "contact"

        def place(self, ctx, subject_id): ...   # the place that keeps it, or None
        def title(self, ctx, subject_id): ...
        def link(self, ctx, subject_id): ...

and say so in your manifest: ``Integration("cases", "<your module>", implements={"contact": ["cases.subject"]})``.
"""
from ..application.ports import Subject

__all__ = ["Subject"]
