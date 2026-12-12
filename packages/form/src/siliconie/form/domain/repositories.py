"""What the application needs from storage. The infrastructure layer provides it."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Protocol
from uuid import UUID

from .entities import Form, Response, Version


class Forms(Protocol):
    def home(self, form_id: UUID) -> UUID | None:
        """The place a form belongs to, from any place. Only the system actor may ask."""
    def get(self, form_id: UUID, *, lock: bool = False) -> Form | None: ...
    def add(self, form: Form) -> None: ...
    def save(self, form: Form) -> None: ...
    def page(self, ctx: Any, permission: str, after: str | None, limit: int, *, status: str = "",
             text: str = "") -> list[Form]:
        """Forms here the caller may see with ``permission``, newest first."""
    def count_by(self, person: UUID) -> int: ...
    def made_by(self, person: UUID) -> list[Form]: ...


class Versions(Protocol):
    def get(self, form_id: UUID, number: int) -> Version | None: ...
    def add(self, version: Version) -> None: ...
    def of(self, form_id: UUID) -> list[Version]: ...


class Responses(Protocol):
    def get(self, form_id: UUID, response_id: UUID) -> Response | None: ...
    def by(self, form_id: UUID, respondent: UUID) -> Response | None: ...
    def home(self, response_id: UUID) -> tuple[UUID, UUID] | None:
        """An answer's form and place, wherever it is (system only)."""

    def find(self, response_id: UUID) -> Response | None:
        """A response of this place, whatever its form."""
    def latest(self, form_id: UUID, respondent: UUID) -> Response | None:
        """A person's newest answer to a form."""
    def add(self, response: Response) -> None: ...
    def save(self, response: Response) -> None: ...
    def delete(self, form_id: UUID, response_id: UUID) -> bool: ...
    def page(self, form_id: UUID, after: str | None, limit: int, *, version: int | None = None) -> list[Response]:
        """Newest first."""
    def all(self, form_id: UUID, *, version: int | None = None) -> Iterable[Response]: ...
    def counts(self, form_id: UUID) -> dict[int, int]:
        """How many answers each version has."""
    def of_person(self, person: UUID) -> list[Response]: ...
    def erase_person(self, person: UUID) -> dict[UUID, int]:
        """Remove a person's answers here; how many each form lost."""
