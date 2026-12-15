"""How assets' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Asset


class Assets(Protocol):
    def get(self, asset_id: UUID) -> Asset | None: ...

    def add(self, item: Asset) -> None: ...

    def save(self, item: Asset) -> None: ...

    def of(self, container_id: UUID, kinds: list[str] | None = None, *, retired: bool = True) -> list[Asset]: ...
