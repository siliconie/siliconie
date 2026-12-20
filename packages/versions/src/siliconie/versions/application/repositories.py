"""Repositories and their branches. Whatever changes one holds its row, so saves happen one at a time."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain.content import text
from ..domain.errors import Refused, Rejected
from . import erasing
from .events import RepositoryRemoved
from .ports import Kind, as_uuid, kind_of, kinds, now, store


def get(ctx: Context, repository_id: Any, *, lock: bool = False) -> e.Repository:
    found = store().repositories.get(as_uuid(repository_id, "no_such_repository"), lock=lock)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_repository")
    return found


def general(ctx: Context, repository_id: Any) -> UUID:
    """The id, when the place's general operations may touch it: not one whose package keeps it to itself."""
    found = get(ctx, repository_id)
    kind = kind_of(found.kind)
    if kind is None or kind.managed:
        raise Refused("no_such_repository")
    return found.id


def opened(ctx: Context, repository_id: Any) -> tuple[e.Repository, Kind]:
    """Held, to be changed."""
    found = get(ctx, repository_id, lock=True)
    if found.status == e.ARCHIVED:
        raise Refused("versions_archived")
    kind = kind_of(found.kind)
    if kind is None:
        raise Refused("versions_kind_missing")
    return found, kind


def listed(ctx: Context, kind: str, status: str, after: str | None, limit: int) -> list[e.Repository]:
    wanted = [name for name, k in kinds().items() if not k.managed and kind in ("", name)]
    return store().repositories.page(ctx.container.id, wanted, status, after, limit)


def about(ctx: Context, subject_type: str, subject_id: Any) -> list[e.Repository]:
    return store().repositories.about(ctx.container.id, subject_type, str(subject_id))


def create(ctx: Context, kind: str, title: str, description: str = "", *, subject_type: str = "",
           subject_id: Any = "", owner: bool = False) -> e.Repository:
    """``owner`` says the caller is the package that owns the kind, which a managed one needs."""
    found = kind_of(kind)
    if found is None or (found.managed and not owner):
        raise Rejected("kind", "versions_kind_unknown")
    s, at = store(), now()
    main = e.Branch(id=new_id(), repository_id=new_id(), name=e.MAIN, created_by=ctx.actor.id, created_at=at,
                    updated_at=at)
    repo = e.Repository(id=main.repository_id, container_id=ctx.container.id, kind=kind, title="",
                        subject_type=text(subject_type, "subject_type", 100),
                        subject_id=text(str(subject_id), "subject_id", 100), main_id=main.id,
                        created_by=ctx.actor.id, created_at=at)
    _details(repo, {"title": title, "description": description})
    s.repositories.add(repo)
    s.branches.add(main)
    return repo


def _details(repo: e.Repository, given: dict[str, Any]) -> None:
    if "title" in given:
        repo.title = text(given["title"], "title", e.MAX_TITLE, required=True)
    if "description" in given:
        repo.description = text(given["description"], "description", 4000, lines=True)
    repo.updated_at = now()


def change(ctx: Context, repository_id: Any, given: dict[str, Any]) -> e.Repository:
    repo, _ = opened(ctx, repository_id)
    _details(repo, given)
    store().repositories.save(repo)
    return repo


def archive(ctx: Context, repository_id: Any, archived: bool) -> e.Repository:
    repo = get(ctx, repository_id, lock=True)
    repo.status, repo.updated_at = e.ARCHIVED if archived else e.ACTIVE, now()
    store().repositories.save(repo)
    return repo


def remove(ctx: Context, repository_id: Any) -> None:
    """For good: every branch, revision and file. Only once it is archived."""
    s = store()
    repo = get(ctx, repository_id, lock=True)
    if repo.status != e.ARCHIVED:
        raise Refused("versions_archive_first")
    held = s.contents.files(repo.id)
    s.repositories.remove(repo.id)
    erasing.drop_files(ctx, held)
    ctx.emit(RepositoryRemoved(repository=repo.id, container=repo.container_id, kind=repo.kind))


# -- branches -------------------------------------------------------------------------------------------------------
def branch(repo: e.Repository, branch_id: Any = None) -> e.Branch:
    """The main branch without an id."""
    found = store().branches.get(as_uuid(branch_id or repo.main_id, "no_such_branch"))
    if found is None or found.repository_id != repo.id:
        raise Refused("no_such_branch")
    return found


def writable(repo: e.Repository, branch_id: Any, manager: bool) -> e.Branch:
    found = branch(repo, branch_id)
    if found.status == e.CLOSED:
        raise Refused("versions_branch_closed")
    if found.protected and not manager:
        raise Refused("versions_branch_protected")
    return found


def branches(ctx: Context, repository_id: Any, status: str, after: str | None, limit: int) -> list[e.Branch]:
    return store().branches.page(get(ctx, repository_id).id, status, after, limit)


def start_branch(ctx: Context, repository_id: Any, name: str, at: Any = None) -> e.Branch:
    """A branch from a revision, or from where another branch is now; the main one without ``at``."""
    repo, _ = opened(ctx, repository_id)
    name = _free(repo, name)
    _room(repo)
    base = revision_at(repo, at)
    if base is None:
        raise Refused("versions_nothing_saved")
    made = e.Branch(id=new_id(), repository_id=repo.id, name=name, head_id=base.id, base_id=base.id,
                    created_by=ctx.actor.id, created_at=now(), updated_at=now())
    store().branches.add(made)
    return made


def _room(repo: e.Repository) -> None:
    if store().branches.count_open(repo.id) >= e.MAX_BRANCHES:
        raise Refused("versions_too_many_branches")


def _free(repo: e.Repository, name: Any, own: UUID | None = None) -> str:
    name = text(name, "name", e.MAX_NAME, required=True)
    found = store().branches.named(repo.id, name)
    if found is not None and found.id != own:
        raise Rejected("name", "taken")
    return name


def change_branch(ctx: Context, repository_id: Any, branch_id: Any, *, name: str | None = None,
                  protected: bool | None = None, closed: bool | None = None, manager: bool = False) -> e.Branch:
    """Who started a branch may rename and close it. Protecting one, a protected one, the main one and others'
    branches take a manager."""
    repo, _ = opened(ctx, repository_id)
    found = branch(repo, branch_id)
    if not manager and (found.created_by != ctx.actor.id or found.protected or protected is not None
                        or found.id == repo.main_id):
        raise Refused("versions_not_your_branch")
    if closed and found.id == repo.main_id:
        raise Refused("versions_main_stays")
    if closed is False and found.status == e.CLOSED:
        _room(repo)
    if closed is not None:
        found.status = e.CLOSED if closed else e.OPEN
    found.name = text(found.name if name is None else name, "name", e.MAX_NAME, required=True)
    if found.status == e.OPEN:  # one opened again may find its name taken
        _free(repo, found.name, found.id)
    if protected is not None:
        found.protected = protected
    found.updated_at = now()
    store().branches.save(found)
    return found


def revision_at(repo: e.Repository, at: Any = None) -> e.Revision | None:
    """``at`` is a revision's id, or a branch's for its latest; the main branch's latest without one. None where
    nothing was saved yet."""
    s = store()
    key = as_uuid(at or repo.main_id, "no_such_revision")
    found = s.revisions.get(key)
    if found is None:
        line = s.branches.get(key)
        if line is None or line.repository_id != repo.id:
            raise Refused("no_such_revision")
        return s.revisions.get(line.head_id) if line.head_id else None
    if found.repository_id != repo.id:
        raise Refused("no_such_revision")
    return found
