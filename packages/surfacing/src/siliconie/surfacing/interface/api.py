"""Surfacing for other packages, such as one whose things are listed.

    from siliconie.surfacing.interface import api as surfacing

    surfacing.refresh("inventory.item", item_id)    # it changed: bring its listing up to date
    surfacing.forget("inventory.item", item_id)     # it was deleted: remove its listing
    surfacing.listing_of("inventory.item", item_id) # its listing, or None
"""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from ..application import listings
from ..application.ports import store
from . import shapes


def refresh(source_type: str, source_id: Any) -> bool:
    """Answers whether the thing has a listing."""
    return listings.refresh(source_type, source_id) is not None


def forget(source_type: str, source_id: Any) -> bool:
    return listings.forget(source_type, source_id)


def auto_list(there: Context, source_type: str, source_id: Any) -> bool:
    """The thing may now be listed: refresh its listing, or list it in its shop where the place lists things on its
    own. Answers whether it has a listing."""
    return listings.auto_list(there, source_type, source_id) is not None


def listing_of(source_type: str, source_id: Any) -> dict[str, Any] | None:
    found = store().listings.of_source(source_type, str(source_id))
    return None if found is None else shapes.brief(found)
