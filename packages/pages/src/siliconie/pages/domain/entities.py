"""What a place's website is: one site per place, whose pages are the items of a versions repository. Staff write
drafts; publishing names the revision the public sees, so drafts never show until they are published."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

KIND = "pages.site"  # the repository kind
PAGE, LINK = "page", "link"
DRAFT, LIVE, OFFLINE = "draft", "live", "offline"
STATUSES = (DRAFT, LIVE, OFFLINE)
SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,78}[a-z0-9])?$")
MOST_PAGES = 500


@dataclass
class Site:
    id: UUID
    container_id: UUID
    repository_id: UUID
    title: str
    tagline: str = ""
    status: str = DRAFT
    home_id: UUID | None = None  # the page shown at the site's root
    published_revision: UUID | None = None
    published_at: datetime | None = None
    published_by: UUID | None = None
    created_at: datetime | None = None
