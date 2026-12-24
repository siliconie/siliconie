"""What other packages may ask of the media library: an asset of the place to show, and a note of where they use
it, so the library knows what is in use. Check your own permissions first."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotFound

from ..application import library
from ..application.ports import refusals
from . import shapes


def asset(ctx: Context, asset_id: UUID) -> dict[str, Any] | None:
    """An asset of this place with a short-lived link, or None."""
    try:
        with refusals():
            return shapes.asset(ctx, library.get(ctx, asset_id))
    except NotFound:
        return None


def use(ctx: Context, asset_id: UUID, kind: str, thing: UUID, label: str = "") -> dict[str, Any]:
    """Note that ``thing`` (of your package's ``kind``, such as ``pages.page``) shows an asset of this place."""
    with refusals():
        return shapes.asset(ctx, library.use(ctx, asset_id, kind, thing, label))


def unuse(ctx: Context, kind: str, thing: UUID, asset_id: UUID | None = None) -> int:
    """``thing`` no longer shows the asset (or any asset, without one)."""
    return library.unuse(ctx, kind, thing, asset_id)
