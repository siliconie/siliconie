"""Repositories for a place's staff (``manage``). Kinds that their own package manages are not here.

Where an operation takes ``at``, ``old`` or ``new``, give a revision's id, or a branch's for its latest revision;
nothing means the main branch."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, allowed, command, page_of, query

from ..application import erasing, reading, repositories, saving
from ..application.ports import files, kinds, refusals
from ..domain import entities as e
from ..domain.errors import Rejected
from . import shapes

STAFF = ["manage"]
READ, WRITE, MANAGE = "versions.read", "versions.write", "versions.manage"
PERMISSIONS = [READ, WRITE, MANAGE]
SHOWN = 50  # items read at once


def _manager(ctx: Context) -> bool:
    return allowed(ctx, MANAGE)


@dataclass
class One:
    id: UUID


# -- repositories ---------------------------------------------------------------------------------------------------
@dataclass
class Nothing:
    pass


@query("versions.kind.list", permission=READ, audiences=STAFF)
def kind_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    """The kinds of repository that can be made here, with their items' types and fields."""
    return {"kinds": [shapes.kind(name, k) for name, k in sorted(kinds().items()) if not k.managed]}


@dataclass
class RepositoryFilter(Page):
    kind: str = ""
    status: str = ""  # active or archived; empty for all


@query("versions.repository.list", permission=READ, audiences=STAFF)
def repository_list(ctx: Context, data: RepositoryFilter) -> dict[str, Any]:
    return page_of(ctx, lambda after, limit: repositories.listed(ctx, data.kind, data.status, after, limit), data,
                   shapes.repository)


@query("versions.repository.show", permission=READ, audiences=STAFF)
def repository_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.repository(repositories.get(ctx, repositories.general(ctx, data.id)))


@dataclass
class CreateRepository:
    title: str
    kind: str = e.DOCUMENT
    description: str = ""


@command("versions.repository.create", permission=WRITE, audiences=STAFF)
def repository_create(ctx: Context, data: CreateRepository) -> dict[str, Any]:
    with refusals():
        return shapes.repository(repositories.create(ctx, data.kind, data.title, data.description))


@dataclass
class UpdateRepository:
    id: UUID
    title: str | None = None
    description: str | None = None


@command("versions.repository.update", permission=WRITE, audiences=STAFF)
def repository_update(ctx: Context, data: UpdateRepository) -> dict[str, Any]:
    given = {k: getattr(data, k) for k in ("title", "description") if getattr(data, k) is not None}
    with refusals():
        return shapes.repository(repositories.change(ctx, repositories.general(ctx, data.id), given))


@dataclass
class ArchiveRepository:
    id: UUID
    archived: bool = True  # False brings it back


@command("versions.repository.archive", permission=MANAGE, audiences=STAFF)
def repository_archive(ctx: Context, data: ArchiveRepository) -> dict[str, Any]:
    with refusals():
        return shapes.repository(repositories.archive(ctx, repositories.general(ctx, data.id), data.archived))


@command("versions.repository.remove", permission=MANAGE, audiences=STAFF)
def repository_remove(ctx: Context, data: One) -> dict[str, Any]:
    """Delete an archived repository with its whole history and files. This cannot be undone."""
    with refusals():
        repositories.remove(ctx, repositories.general(ctx, data.id))
    return {"removed": True}


# -- reading --------------------------------------------------------------------------------------------------------
@dataclass
class TreeAt:
    repository: UUID
    at: UUID | None = None


@query("versions.tree", permission=READ, audiences=STAFF)
def tree(ctx: Context, data: TreeAt) -> dict[str, Any]:
    """The items in reading order, each with its title and parent. ``versions.item.show`` has what they say."""
    with refusals():
        return shapes.tree(reading.at(ctx, repositories.general(ctx, data.repository), data.at))


@dataclass
class ItemsAt:
    repository: UUID
    items: list[UUID]
    at: UUID | None = None


@query("versions.item.show", permission=READ, audiences=STAFF)
def item_show(ctx: Context, data: ItemsAt) -> dict[str, Any]:
    """What up to 50 items say: title, body and fields."""
    with refusals():
        if len(data.items) > SHOWN:
            raise Rejected("items", "too_many")
        shown = reading.at(ctx, repositories.general(ctx, data.repository), data.at)
        return {"revision": shapes.revision(shown.revision),
                "items": shapes.items(shown, reading.items(shown, data.items))}


@dataclass
class HistoryFilter(Page):
    repository: UUID = field(kw_only=True)
    at: UUID | None = None
    item: UUID | None = None  # only the revisions that changed it


@query("versions.history", permission=READ, audiences=STAFF)
def history(ctx: Context, data: HistoryFilter) -> dict[str, Any]:
    """The revisions behind a branch or a revision, newest first, also those from before the branch was started."""
    with refusals():
        key = repositories.general(ctx, data.repository)
        return page_of(ctx, lambda after, limit: reading.history(ctx, key, data.at, data.item, after, limit), data,
                       shapes.revision)


@dataclass
class Compare:
    repository: UUID
    old: UUID | None = None
    new: UUID | None = None


@query("versions.compare", permission=READ, audiences=STAFF)
def compare(ctx: Context, data: Compare) -> dict[str, Any]:
    """The items added, edited, moved and removed between two revisions."""
    with refusals():
        return shapes.compared(*reading.compared(ctx, repositories.general(ctx, data.repository), data.old, data.new))


@dataclass
class CompareItem:
    repository: UUID
    item: UUID
    old: UUID | None = None
    new: UUID | None = None


@query("versions.item.compare", permission=READ, audiences=STAFF)
def item_compare(ctx: Context, data: CompareItem) -> dict[str, Any]:
    """What one item said in each, which fields differ, and the parts of its body that do: lines marked ``-`` (old),
    ``+`` (new) or ``=`` (both)."""
    with refusals():
        return shapes.item_compared(reading.item_compared(ctx, repositories.general(ctx, data.repository), data.item,
                                                          data.old, data.new))


# -- saving ---------------------------------------------------------------------------------------------------------
@dataclass
class Save:
    repository: UUID
    changes: list[Any]
    seen: UUID | None  # the revision being edited; null when the branch is still empty
    branch: UUID | None = None  # none for the main branch
    message: str = ""


@command("versions.save", permission=WRITE, audiences=STAFF)
def save(ctx: Context, data: Save) -> dict[str, Any]:
    """Save changes as one revision, all or none. Refused when the branch moved on from ``seen``.

    Each change has an ``op``: ``add`` (type, title, body, fields, parent, after, ref), ``update`` (item, and any of
    title, body, fields), ``move`` (item, parent, after), ``remove`` (item, children: remove or keep) or ``restore``
    (item, revision). ``after`` names the sibling it follows, null for first; left out, it goes last. ``ref`` is a
    name of your own for a new item, to use in later changes; ``added`` answers their ids."""
    with refusals():
        made, added = saving.save(ctx, repositories.general(ctx, data.repository), data.changes, branch=data.branch,
                                  seen=data.seen, message=data.message, manager=_manager(ctx))
        return {"revision": shapes.revision(made), "added": added}


@dataclass
class Restore:
    repository: UUID
    revision: UUID
    seen: UUID | None
    branch: UUID | None = None
    message: str = ""


@command("versions.restore", permission=WRITE, audiences=STAFF)
def restore(ctx: Context, data: Restore) -> dict[str, Any]:
    """Go back to how everything was at a revision, as a new revision. Nothing in between is lost."""
    with refusals():
        return {"revision": shapes.revision(
            saving.restore(ctx, repositories.general(ctx, data.repository), data.revision, branch=data.branch,
                           seen=data.seen, message=data.message, manager=_manager(ctx)))}


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


@command("versions.file.upload", permission=WRITE, audiences=STAFF)
def file_upload(ctx: Context, data: Upload) -> dict[str, Any]:
    """Start uploading a file to name in an item's field. Answers the file and where to send its bytes."""
    with refusals():
        return files().start(ctx, data.name, data.content_type, data.size)


@dataclass
class OpenFile:
    repository: UUID
    content: UUID  # the content that names the file
    file: UUID


@query("versions.file.open", permission=READ, audiences=STAFF)
def file_open(ctx: Context, data: OpenFile) -> dict[str, Any]:
    """A short-lived link to a file an item names."""
    with refusals():
        return reading.file_link(ctx, repositories.general(ctx, data.repository), data.content, data.file)


@dataclass
class EraseContent:
    repository: UUID
    content: UUID


@command("versions.content.erase", permission=MANAGE, audiences=STAFF)
def content_erase(ctx: Context, data: EraseContent) -> dict[str, Any]:
    """Erase for good what an item said at one time, such as a password typed by mistake, with its files, from every
    revision. The revisions stay. This cannot be undone."""
    with refusals():
        repo = repositories.get(ctx, repositories.general(ctx, data.repository), lock=True)
        return {"content": shapes.content(erasing.content(ctx, repo, data.content))}


# -- branches -------------------------------------------------------------------------------------------------------
@dataclass
class BranchFilter(Page):
    repository: UUID = field(kw_only=True)
    status: str = e.OPEN  # open or closed; empty for all


@query("versions.branch.list", permission=READ, audiences=STAFF)
def branch_list(ctx: Context, data: BranchFilter) -> dict[str, Any]:
    with refusals():
        key = repositories.general(ctx, data.repository)
        return page_of(ctx, lambda after, limit: repositories.branches(ctx, key, data.status, after, limit), data,
                       shapes.branch)


@dataclass
class CreateBranch:
    repository: UUID
    name: str
    at: UUID | None = None  # where it starts


@command("versions.branch.create", permission=WRITE, audiences=STAFF)
def branch_create(ctx: Context, data: CreateBranch) -> dict[str, Any]:
    with refusals():
        return shapes.branch(repositories.start_branch(ctx, repositories.general(ctx, data.repository), data.name,
                                                       data.at))


@dataclass
class UpdateBranch:
    repository: UUID
    id: UUID
    name: str | None = None
    protected: bool | None = None  # only managers save to it
    closed: bool | None = None


@command("versions.branch.update", permission=WRITE, audiences=STAFF)
def branch_update(ctx: Context, data: UpdateBranch) -> dict[str, Any]:
    """Rename or close a branch you started. Managers do so for any, and protect them."""
    with refusals():
        return shapes.branch(repositories.change_branch(
            ctx, repositories.general(ctx, data.repository), data.id, name=data.name, protected=data.protected,
            closed=data.closed, manager=_manager(ctx)))


# -- editions -------------------------------------------------------------------------------------------------------
@dataclass
class EditionFilter(Page):
    repository: UUID = field(kw_only=True)


@query("versions.edition.list", permission=READ, audiences=STAFF)
def edition_list(ctx: Context, data: EditionFilter) -> dict[str, Any]:
    with refusals():
        key = repositories.general(ctx, data.repository)
        return page_of(ctx, lambda after, limit: reading.editions(ctx, key, after, limit), data, shapes.edition)


@dataclass
class NameEdition:
    repository: UUID
    name: str  # such as "2026 edition"
    at: UUID | None = None
    note: str = ""


@command("versions.edition.create", permission=MANAGE, audiences=STAFF)
def edition_create(ctx: Context, data: NameEdition) -> dict[str, Any]:
    """Name a revision. The edition always shows that revision, whatever is saved later."""
    with refusals():
        return shapes.edition(reading.name_edition(ctx, repositories.general(ctx, data.repository), data.name,
                                                   data.at, data.note))


@dataclass
class RemoveEdition:
    repository: UUID
    id: UUID


@command("versions.edition.remove", permission=MANAGE, audiences=STAFF)
def edition_remove(ctx: Context, data: RemoveEdition) -> dict[str, Any]:
    """Take the name away. The revision stays."""
    with refusals():
        reading.remove_edition(ctx, repositories.general(ctx, data.repository), data.id)
    return {"removed": True}


OPERATIONS = [
    kind_list, repository_list, repository_show, repository_create, repository_update, repository_archive,
    repository_remove, tree, item_show, history, compare, item_compare, save, restore, file_upload, file_open,
    content_erase, branch_list, branch_create, branch_update, edition_list, edition_create, edition_remove]
