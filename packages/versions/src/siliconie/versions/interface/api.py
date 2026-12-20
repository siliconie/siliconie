"""What other packages may use of versions. Errors are the kernel's (Invalid, NotFound, Conflict).

Declare a kind of repository in your manifest, and plug in what its items are:

    types=[TypeSpec("courses.course", extends="versions.repository", parent_version=1)]

    @plugin("courses_course")
    class Course(Kind):
        type = "courses.course"
        label = _("Course")
        managed = True                      # only this package shows and changes them
        items = (ItemType("unit", _("Unit"), under=("",)),
                 ItemType("lesson", _("Lesson"), fields=(Field("minutes", NUMBER),), under=("unit",)))

Then, inside your own operations, after checking who may:

    from siliconie.versions.interface import api as versions

    repo = versions.create(ctx, "courses.course", "Beekeeping", subject_type="courses.course", subject_id=course.id)
    made = versions.save(ctx, repo["id"], [{"op": "add", "type": "unit", "title": "Hives", "ref": "u"},
                                           {"op": "add", "type": "lesson", "title": "Tools", "parent": "u"}])
    versions.tree(ctx, repo["id"])

``ctx`` is in the repository's place. ``at`` is a revision's id, or a branch's for its latest revision; nothing means
the main branch. The changes ``save`` takes are in ``versions.save``'s description."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import erasing, reading, repositories, saving
from ..application.ports import Kind, files, kind_of, refusals  # noqa: F401 - Kind is for packages with kinds
from ..application.saving import ANY
from ..domain.content import CHOICE, DATE, FILE, NUMBER, TEXT, YES_NO, Field, ItemType  # noqa: F401 - for kinds
from ..domain.entities import COPY, MERGE
from ..domain.errors import Rejected  # noqa: F401 - for a kind's ``clean``
from . import shapes


def create(ctx: Context, kind: str, title: str, description: str = "", *, subject_type: str = "",
           subject_id: Any = "") -> dict[str, Any]:
    with refusals():
        return shapes.repository(repositories.create(ctx, kind, title, description, subject_type=subject_type,
                                                     subject_id=subject_id, owner=True))


def kind(name: str) -> dict[str, Any] | None:
    """A kind's item types and their fields, or None when the package that owns it is not installed."""
    found = kind_of(name)
    return shapes.kind(name, found) if found else None


def general(ctx: Context, repository_id: Any) -> dict[str, Any]:
    """The repository, for the general operations of a package that works on any: there is no such repository when its
    own package manages it."""
    with refusals():
        return shapes.repository(repositories.get(ctx, repositories.general(ctx, repository_id)))


def repository(ctx: Context, repository_id: Any) -> dict[str, Any]:
    with refusals():
        return shapes.repository(repositories.get(ctx, repository_id))


def about(ctx: Context, subject_type: str, subject_id: Any) -> list[dict[str, Any]]:
    """The place's repositories about something, oldest first."""
    return [shapes.repository(r) for r in repositories.about(ctx, subject_type, subject_id)]


def update(ctx: Context, repository_id: Any, **given: Any) -> dict[str, Any]:
    """Change its ``title`` or ``description``."""
    with refusals():
        return shapes.repository(repositories.change(ctx, repository_id, given))


def archive(ctx: Context, repository_id: Any, archived: bool = True) -> dict[str, Any]:
    with refusals():
        return shapes.repository(repositories.archive(ctx, repository_id, archived))


def remove(ctx: Context, repository_id: Any) -> None:
    """Delete an archived repository with its whole history and files."""
    with refusals():
        repositories.remove(ctx, repository_id)


def save(ctx: Context, repository_id: Any, changes: list[dict[str, Any]], *, branch: Any = None, seen: Any = ANY,
         message: str = "", manager: bool = True) -> dict[str, Any]:
    """Save changes as one revision: ``{"revision", "added": {ref: id}}``. Pass ``seen``, the revision the person was
    looking at, whenever a person is editing. ``manager`` False refuses protected branches."""
    with refusals():
        made, added = saving.save(ctx, repository_id, changes, branch=branch, seen=seen, message=message,
                                  manager=manager)
        return {"revision": shapes.revision(made), "added": added}


def restore(ctx: Context, repository_id: Any, revision_id: Any, *, branch: Any = None, seen: Any = ANY,
            message: str = "", manager: bool = True) -> dict[str, Any]:
    with refusals():
        return shapes.revision(saving.restore(ctx, repository_id, revision_id, branch=branch, seen=seen,
                                              message=message, manager=manager))


def tree(ctx: Context, repository_id: Any, at: Any = None) -> dict[str, Any]:
    """``{"revision", "items"}``: the items in reading order, without their bodies and fields."""
    with refusals():
        return shapes.tree(reading.at(ctx, repository_id, at))


def items(ctx: Context, repository_id: Any, ids: list[Any], at: Any = None) -> list[dict[str, Any]]:
    """What some items say."""
    with refusals():
        shown = reading.at(ctx, repository_id, at)
        return shapes.items(shown, reading.items(shown, ids))


def history(ctx: Context, repository_id: Any, at: Any = None, *, item: UUID | None = None, after: Any = None,
            limit: int = 50) -> list[dict[str, Any]]:
    """Newest first; those before the revision ``after``, if given."""
    with refusals():
        return [shapes.revision(r) for r in reading.history(ctx, repository_id, at, item,
                                                            str(after) if after else None, limit)]


def compare(ctx: Context, repository_id: Any, old: Any, new: Any) -> dict[str, Any]:
    with refusals():
        return shapes.compared(*reading.compared(ctx, repository_id, old, new))


def compare_item(ctx: Context, repository_id: Any, item: Any, old: Any, new: Any) -> dict[str, Any]:
    with refusals():
        return shapes.item_compared(reading.item_compared(ctx, repository_id, item, old, new))


def contents(ctx: Context, repository_id: Any, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    """Contents by their ids, whatever revision they are in."""
    with refusals():
        return {x.id: shapes.content(x) for x in reading.contents(ctx, repository_id, ids)}


def graph(ctx: Context, repository_id: Any, upto: int, limit: int = 500
          ) -> list[tuple[UUID, int, UUID | None, UUID | None]]:
    """How revisions follow from one another: ``(id, number, parent, merged)``, newest first from ``upto`` down. A
    revision's number is above those of everything before it."""
    with refusals():
        return reading.graph(ctx, repository_id, upto, limit)


def put(ctx: Context, repository_id: Any, items: list[dict[str, Any]], *, branch: Any = None, seen: Any = ANY,
        merged: Any = None, copied: bool = False, message: str = "", manager: bool = True) -> dict[str, Any]:
    """Make a whole tree the branch's next revision, as after a merge. ``items`` are ``{"id", "parent", "content"}``,
    parents before what is under them and siblings in order; a content is the id of one the item has, or a new
    ``{"title", "body", "fields"}``. ``merged`` is another branch's revision that is now wholly in this one. An
    item the repository never had needs a new id and its ``type``. ``copied`` says it comes from another repository."""
    with refusals():
        return shapes.revision(saving.put(ctx, repository_id, items, branch=branch, seen=seen, merged=merged,
                                          how=COPY if copied else MERGE, message=message, manager=manager))


def branch(ctx: Context, repository_id: Any, branch_id: Any = None) -> dict[str, Any]:
    """A branch; the main one without an id."""
    with refusals():
        return shapes.branch(repositories.branch(repositories.get(ctx, repository_id), branch_id))


def branch_start(ctx: Context, repository_id: Any, name: str, at: Any = None) -> dict[str, Any]:
    with refusals():
        return shapes.branch(repositories.start_branch(ctx, repository_id, name, at))


def branch_change(ctx: Context, repository_id: Any, branch_id: Any, *, name: str | None = None,
                  protected: bool | None = None, closed: bool | None = None) -> dict[str, Any]:
    with refusals():
        return shapes.branch(repositories.change_branch(ctx, repository_id, branch_id, name=name, protected=protected,
                                                        closed=closed, manager=True))


def branches(ctx: Context, repository_id: Any, status: str = "open") -> list[dict[str, Any]]:
    with refusals():
        return [shapes.branch(b) for b in repositories.branches(ctx, repository_id, status, None, 1000)]


def edition(ctx: Context, repository_id: Any, name: str, at: Any = None, note: str = "") -> dict[str, Any]:
    """Name a revision."""
    with refusals():
        return shapes.edition(reading.name_edition(ctx, repository_id, name, at, note))


def editions(ctx: Context, repository_id: Any) -> list[dict[str, Any]]:
    with refusals():
        return [shapes.edition(x) for x in reading.editions(ctx, repository_id, None, 1000)]


def upload(ctx: Context, name: str, content_type: str, size: int) -> dict[str, Any]:
    """``{"file", "upload"}``: a new file to name in a field, and where to send its bytes."""
    with refusals():
        return files().start(ctx, name, content_type, size)


def copy_file(ctx: Context, file_id: Any, there: Context) -> str:
    """A file named in a field, for a repository of the place where ``there`` is. Answers the new file's id. Check
    first that the person may see the repository it is from."""
    with refusals():
        return files().copy(ctx, str(file_id), there)


def file_link(ctx: Context, repository_id: Any, content_id: UUID, file_id: UUID) -> dict[str, Any]:
    with refusals():
        return reading.file_link(ctx, repository_id, content_id, file_id)


def erase(ctx: Context, repository_id: Any, content_id: Any) -> None:
    """Erase for good what an item said at one time. The revisions stay."""
    with refusals():
        erasing.content(ctx, repositories.get(ctx, repository_id, lock=True), content_id)
