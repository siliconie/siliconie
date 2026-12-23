"""What is kept to be found."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

MOST_WORDS = 8
MOST_RESULTS = 50


@dataclass
class Document:
    id: UUID
    container_id: UUID
    type: str  # such as "contacts.contact"
    source_id: str
    title: str
    snippet: str = ""
    body: str = ""  # the words to match beside the title
    link: str = ""
    facts: dict[str, Any] = field(default_factory=dict)  # a few to show in the result: status, amount
    permission: str = ""  # needed to see it; empty with ``public``
    public: bool = False  # anyone who may search the place finds it, whatever its permission
    indexed_at: datetime | None = None
