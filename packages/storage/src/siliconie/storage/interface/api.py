"""Storage for other packages. A package keeps files for its own records (an answer's attachment, a product's
photo) with a ``purpose`` it owns, checks its own permissions, and asks storage for links when people need the
bytes. ``ctx`` is in the place the file belongs to.

    from siliconie.storage.interface import api as storage

    file, upload = storage.start(ctx, "receipt.pdf", "application/pdf", 48213, purpose="form.answer")
    # give ``upload`` to the client; keep file["id"] on your record once it is ready
    storage.link(ctx, file_id)["url"]
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound

from ..application import files
from . import shapes


def start(ctx: Context, name: str, content_type: str, size: int, purpose: str,
          person: UUID | None = None, default: tuple[float, list[str]] | None = None
          ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start an upload kept for ``purpose`` (a name your package owns, such as ``form.answer``). Answers the file
    and where to send its bytes. ``default`` is your purpose's own limits, (megabytes, types such as
    ``["audio/*"]``), used unless the place sets its own in ``storage.purposes``."""
    f, target = files.start(ctx, name, content_type, size, purpose=purpose, person=person, default=default)
    return shapes.file(f), target


def keep(ctx: Context, name: str, content_type: str, data: bytes, purpose: str, person: UUID | None = None,
         default: tuple[float, list[str]] | None = None) -> dict[str, Any]:
    """Bytes the platform already has, such as a file moved from another system, kept at once as a ready file of
    this place for ``purpose``, within its limits."""
    return shapes.file(files.keep(ctx, name, content_type, data, purpose=purpose, person=person, default=default))


def limits(ctx: Context, purpose: str, default: tuple[float, list[str]] | None = None) -> dict[str, Any]:
    """What an upload for ``purpose`` may be here, to tell people before they upload: ``{"max_bytes", "types"}``
    (no types: any)."""
    largest, types = files.limits(ctx, purpose, default)
    return {"max_bytes": largest, "types": types}


def file(ctx: Context, file_id: UUID) -> dict[str, Any] | None:
    """A file of this place, or None."""
    try:
        return shapes.file(files.get(ctx, file_id))
    except NotFound:
        return None


def finish(ctx: Context, file_id: UUID) -> dict[str, Any]:
    return shapes.file(files.finish(ctx, file_id))


def copy(ctx: Context, file_id: UUID, there: Context, *, purpose: str, person: UUID | None = None) -> dict[str, Any]:
    """The same bytes as a new file of another place, where ``there`` is, within that place's limits. Check first that
    the person may have them there."""
    return shapes.file(files.copy(ctx, files.get(ctx, file_id), there, purpose=purpose, person=person))


def read(ctx: Context, file_id: UUID, *, most: int = 10 * 1024 * 1024) -> tuple[str, bytes]:
    """A ready file's type and bytes, at most ``most`` bytes, for work done on the server. Check first that the
    person may read it."""
    f = files.get(ctx, file_id)
    return f.content_type, files.read(ctx, f, most)


def link(ctx: Context, file_id: UUID, *, download: bool = False) -> dict[str, Any]:
    """A short-lived link to a ready file's bytes: ``{"url", "expires_at"}``."""
    return files.link(ctx, files.get(ctx, file_id), download=download)


def delete(ctx: Context, file_id: UUID) -> None:
    files.delete(ctx, files.get(ctx, file_id))
