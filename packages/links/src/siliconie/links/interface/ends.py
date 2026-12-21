"""For a package whose things can be linked, such as a document's items: plug in an ``End``. To add a kind of link of
your own, plug in a ``Kind``.

    from siliconie.kernel import plugin
    from siliconie.links.interface.ends import End, Kind

    @plugin("notes_links")
    class Notes(End):
        type = "notes.note"

        def place(self, ctx, thing_id): ...        # its place, or None when there is no such note
        def within(self, ctx, thing_id): ...       # what it is part of, if anything: its notebook
        def can_see(self, ctx, thing_id): ...      # may the person see it?
        def can_link(self, ctx, thing_id): ...     # may they change it, and so link from it?
        def about(self, ctx, thing_ids): ...       # {id: {"title": ..., "link": ...}}

    @plugin("interprets")
    class Interprets(Kind):
        kind, label, inverse = "interprets", "interprets", "interpreted by"
        from_types, to_types = ("laws.interpretation",), ("laws.act", "laws.section")

Declare in your manifest that the type implements ``links.end``. When a note goes, call
``siliconie.links.interface.api.forget``; when a notebook goes, ``forget_within``.
"""
from ..application.ports import End, Kind

__all__ = ["End", "Kind"]
