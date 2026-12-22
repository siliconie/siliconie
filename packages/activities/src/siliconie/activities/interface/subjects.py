"""For a package whose records activities can be about, such as contacts or deals: plug in a ``Subject``.

    from siliconie.kernel import plugin
    from siliconie.activities.interface.subjects import Subject

    @plugin("contact_activities")
    class Contacts(Subject):
        type = "contact"

        def place(self, ctx, subject_id): ...   # the place that keeps it, or None
        def title(self, ctx, subject_id): ...   # its name, for lists and reminders
        def link(self, ctx, subject_id): ...    # where it is seen

and say so in your manifest: ``Integration("activities", "<your module>", implements={"contact":
["activities.subject"]})``. When one of your records becomes another, as merged contacts do, call
``siliconie.activities.interface.api.move_subject``.
"""
from ..application.ports import Subject

__all__ = ["Subject"]
