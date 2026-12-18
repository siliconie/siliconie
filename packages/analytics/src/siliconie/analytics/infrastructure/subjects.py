"""What a thing is called in analytics: its market listing where it is listed, so views in the market and
purchases through commerce count for the same thing."""
from __future__ import annotations

from typing import Any

LISTING = "surfacing.listing"


def listing_or(source_type: str, source_id: Any) -> tuple[str, str]:
    try:
        from siliconie.surfacing.interface import api as surfacing
    except ImportError:
        return source_type, str(source_id)
    found = surfacing.listing_of(source_type, source_id)
    return (LISTING, str(found["id"])) if found else (source_type, str(source_id))
