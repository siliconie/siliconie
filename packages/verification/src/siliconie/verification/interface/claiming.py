"""What a place's managers and a person share: the shapes of making and following claims."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Page


@dataclass
class One:
    id: UUID


@dataclass
class Filter(Page):
    status: str = ""
    kind: str = ""


@dataclass
class Submit:
    kind: str  # identity, business_registration, tax_registration, licence, permit, representative, ...
    title: str
    details: dict[str, Any] = field(default_factory=dict)  # numbers, issuer, holder: shown to staff, never public
    evidence: list[dict[str, Any]] = field(default_factory=list)  # [{"file": <uploaded file id>, "label": ""}]


@dataclass
class Again:
    id: UUID
    title: str | None = None
    details: dict[str, Any] | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Upload:
    name: str
    content_type: str
    size: int


def given_of(data: Any) -> dict[str, Any]:
    return {k: v for k, v in vars(data).items() if k != "id" and v is not None}
