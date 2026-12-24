"""What the media library keeps: assets (a picture, a video, a recording, a document) whose bytes storage holds,
in folders, with words for people who can't see them, and a note of where each is used."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

IMAGE, VIDEO, AUDIO, DOCUMENT, OTHER = "image", "video", "audio", "document", "other"
KINDS = (IMAGE, VIDEO, AUDIO, DOCUMENT, OTHER)
MOST_TAGS, MOST_DEPTH, MOST_FOLDERS = 10, 5, 500


@dataclass
class Folder:
    id: UUID
    container_id: UUID
    name: str
    parent_id: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Asset:
    id: UUID
    container_id: UUID
    file_id: UUID
    name: str
    kind: str = OTHER
    content_type: str = ""
    size: int = 0
    alt: str = ""  # what a picture shows, for people who can't see it
    caption: str = ""
    credit: str = ""  # who made it, where it came from
    folder_id: UUID | None = None
    tags: list[str] = field(default_factory=list)
    uploaded_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Use:
    """Something of another package that shows an asset (a page, a product, an event)."""

    id: UUID
    asset_id: UUID
    kind: str
    thing: UUID
    label: str = ""


def kind_of(content_type: str) -> str:
    top = (content_type or "").split("/", 1)[0].lower()
    if top in (IMAGE, VIDEO, AUDIO):
        return top
    if content_type in ("application/pdf", "text/plain", "text/csv") or content_type.startswith(
            "application/vnd.openxmlformats") or content_type.startswith("application/msword"):
        return DOCUMENT
    return OTHER
