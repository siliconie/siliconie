"""Ways of paying a person chose to keep for next time. Kept only when they ask (a box they tick while paying, or
adding one themselves), shown only to them, removed when they say, and forgotten when their account closes. A
card is kept by the provider: here only its handle and a label, never the card number."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .ports import store


def remember(person: UUID, kind: str, account: str, *, network: str = "", provider: str = "", token: str = "",
             label: str = "") -> dict[str, Any]:
    return store().saved.remember(person, kind, account, network=network, provider=provider, token=token,
                                  label=label)


def listing(person: UUID) -> list[dict[str, Any]]:
    return store().saved.listing(person)


def prefer(person: UUID, saved: UUID) -> dict[str, Any]:
    return store().saved.prefer(person, saved)


def remove(person: UUID, saved: UUID) -> None:
    store().saved.remove(person, saved)
