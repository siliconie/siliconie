"""Inputs shared by the operations."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from siliconie.kernel import Page


@dataclass
class About:
    type: str  # what kind of thing, such as "commerce.item"
    subject: str  # its id


@dataclass
class Listing(Page):
    type: str = ""
    subject: str = ""


@dataclass
class One:
    id: UUID
