"""A container's path: the ids from the root down to the container itself."""
from __future__ import annotations

from uuid import UUID

Path = tuple[UUID, ...]


def child(parent: Path, cid: UUID) -> Path:
    return (*parent, cid)


def depth(path: Path) -> int:
    """A root has depth 1."""
    return len(path)


def parent_of(path: Path) -> UUID | None:
    return path[-2] if len(path) > 1 else None


def is_within(path: Path, other: Path) -> bool:
    """Whether ``path`` is ``other`` or below it."""
    return path[: len(other)] == other


def rebase(path: Path, old: Path, new: Path) -> Path:
    """Move a path that lies within ``old`` so that it lies within ``new`` instead."""
    if not is_within(path, old):
        raise ValueError("the path is not within the old prefix")
    return (*new, *path[len(old):])
