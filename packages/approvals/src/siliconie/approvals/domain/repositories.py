"""What the application needs from storage. Lookups answer None when there is nothing; pages answer up to ``limit``
records with an id greater than ``after``, in id order."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol
from uuid import UUID

from .entities import Decision, Flow, Request


class Flows(Protocol):
    def among(self, places: Iterable[UUID], subject_type: str) -> dict[UUID, Flow]:
        """The flows for a type in any of these places, by place."""

    def put(self, flow: Flow) -> None:
        """Keep it in place of the one its place had for the type."""

    def remove(self, place: UUID, subject_type: str) -> bool: ...


class Requests(Protocol):
    def get(self, request_id: UUID) -> Request | None: ...
    def locked(self, request_id: UUID) -> Request | None: ...
    def latest(self, place: UUID, subject_type: str, subject_id: str, *, lock: bool = False) -> Request | None: ...
    def page(self, place: UUID, status: str, subject_type: str, after: str | None, limit: int) -> list[Request]: ...
    def waiting_for(self, place: UUID, person: UUID, roles: list[str], after: str | None, limit: int) -> list[Request]:
        """Those waiting at a step that names the person or one of the roles, and that do not bar the person."""

    def asked_by(self, place: UUID, person: UUID, after: str | None, limit: int) -> list[Request]: ...
    def add(self, request: Request) -> bool:
        """False when one is already waiting for the same thing."""

    def save(self, request: Request) -> None: ...
    def of_person(self, person: UUID) -> list[Request]: ...


class Decisions(Protocol):
    def of_request(self, request_id: UUID) -> list[Decision]: ...
    def add(self, decision: Decision) -> None: ...
    def of_person(self, person: UUID) -> list[Decision]: ...
    def forget_notes(self, person: UUID) -> int:
        """Clear what the person wrote, in decisions and requests; how many had a note."""
