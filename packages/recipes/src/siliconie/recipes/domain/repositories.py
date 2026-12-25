"""What recipes need from storage."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Recipe


class Recipes(Protocol):
    def get(self, key: UUID) -> Recipe | None: ...
    def add(self, item: Recipe) -> None: ...
    def save(self, item: Recipe) -> None: ...
    def of(self, place: UUID) -> list[Recipe]: ...
