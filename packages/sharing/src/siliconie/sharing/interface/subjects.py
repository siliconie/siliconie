"""For a package whose things can be shared by a private link, such as a document: plug in a ``Subject``.

    from siliconie.kernel import plugin
    from siliconie.sharing.interface.subjects import Refused, Rejected, Subject

    @plugin("notes_shares")
    class Notes(Subject):
        type = "notes.note"

        def place(self, ctx, thing_id): ...              # its place, or None when there is no such note
        def can_share(self, ctx, thing_id): ...          # may the person let strangers see it?
        def about(self, ctx, thing_ids): ...             # {id: {"title": ..., "link": ...}}, for lists
        def view(self, ctx, thing_id, options): ...      # what a holder sees

Declare in your manifest that the type implements ``sharing.subject``. When a note goes, call
``siliconie.sharing.interface.api.forget``; when a notebook goes, ``forget_within``.
"""
from ..application.ports import Subject
from ..domain.errors import Refused, Rejected

__all__ = ["Refused", "Rejected", "Subject"]
