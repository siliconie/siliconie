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
          person: UUID | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start an upload kept for ``purpose`` (a name your package owns, such as ``form.answer``). Answers the file
    and where to send its bytes."""
    f, target = files.start(ctx, name, content_type, size, purpose=purpose, person=person)
    return shapes.file(f), target


def file(ctx: Context, file_id: UUID) -> dict[str, Any] | None:
    """A file of this place, or None."""
    try:
        return shapes.file(files.get(ctx, file_id))
    except NotFound:
        return None


def finish(ctx: Context, file_id: UUID) -> dict[str, Any]:
    return shapes.file(files.finish(ctx, file_id))


def link(ctx: Context, file_id: UUID, *, download: bool = False) -> dict[str, Any]:
    """A short-lived link to a ready file's bytes: ``{"url", "expires_at"}``."""
    return files.link(ctx, files.get(ctx, file_id), download=download)


def delete(ctx: Context, file_id: UUID) -> None:
    files.delete(ctx, files.get(ctx, file_id))
