"""Pictures from the place's media library, where media is installed."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin
from siliconie.media.interface import api as media

from ..application.ports import Pictures


@plugin("media", default=True)
class MediaPictures(Pictures):
    def link(self, ctx: Any, asset_id: str) -> dict[str, Any] | None:
        try:
            found = media.asset(ctx, UUID(str(asset_id)))
        except ValueError:
            return None
        return {"url": found["url"], "alt": found["alt"]} if found else None

    def published(self, ctx: Any, site_id: UUID, asset_ids: list[str]) -> None:
        media.unuse(ctx, "pages.site", site_id)
        for asset_id in asset_ids:
            try:
                media.use(ctx, UUID(asset_id), "pages.site", site_id, "Website")
            except Exception:  # noqa: BLE001 - a picture that is gone just isn't noted
                pass


PLUGINS = [MediaPictures]
LISTENERS: list[Any] = []
