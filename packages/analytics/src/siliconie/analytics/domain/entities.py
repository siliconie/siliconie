"""What analytics keeps. Nothing here carries a person's id except the visitor link and consent: facts carry a
pseudonymous key, so erasure is one delete and rotating the key unlinks history."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

# What a browser may send: about pages and components, never their text.
PAGE_VIEW, PAGE_LEAVE, IMPRESSION, CLICK, SEARCH, INTERACTION = (
    "page_view", "page_leave", "impression", "click", "search", "interaction")
FORM_START, FORM_SUBMIT, FORM_ABANDON, ERROR, EXPOSURE = (
    "form_start", "form_submit", "form_abandon", "error", "exposure")
BROWSER_KINDS = (PAGE_VIEW, PAGE_LEAVE, IMPRESSION, CLICK, SEARCH, INTERACTION, FORM_START, FORM_SUBMIT,
                 FORM_ABANDON, ERROR, EXPOSURE)

# What a person did to a thing, recorded by the server from packages' events (and views from the browser).
VIEW, ADD_TO_CART, PURCHASE, RETURN, LIKE, SAVE, SHARE, RATE, FOLLOW, SUBSCRIBE, CONTRIBUTE, MESSAGE = (
    "view", "add_to_cart", "purchase", "return", "like", "save", "share", "rate", "follow", "subscribe",
    "contribute", "message")
INTERACTIONS = (VIEW, ADD_TO_CART, PURCHASE, RETURN, LIKE, SAVE, SHARE, RATE, FOLLOW, SUBSCRIBE, CONTRIBUTE,
                MESSAGE)
KINDS = BROWSER_KINDS + INTERACTIONS

# How strongly each says the person wants the thing, for recommendations.
WEIGHTS = {VIEW: 1.0, IMPRESSION: 0.0, CLICK: 1.0, ADD_TO_CART: 3.0, PURCHASE: 6.0, RETURN: -4.0, LIKE: 3.0,
           SAVE: 4.0, SHARE: 3.0, RATE: 2.0, FOLLOW: 3.0, SUBSCRIBE: 6.0, CONTRIBUTE: 4.0}

# Consent, lowest first: essential keeps counts with no visitor or key; analytics keeps a pseudonymous history;
# personalisation also lets it shape what the person is shown.
ESSENTIAL, ANALYTICS, PERSONALISATION = "essential", "analytics", "personalisation"
CONSENTS = (ESSENTIAL, ANALYTICS, PERSONALISATION)

BROWSER, SERVER = "browser", "server"
CO_VIEW, CO_BUY = "co_view", "co_buy"


@dataclass
class Event:
    id: UUID
    at: datetime
    received_at: datetime
    kind: str
    source: str = BROWSER
    visitor: UUID | None = None  # None under essential consent
    key: str = ""  # the person's pseudonymous key, "" when anonymous or under essential consent
    session: UUID | None = None
    container_id: UUID | None = None
    verified: bool = False  # the container is real: the person is a member, or the server recorded it there
    route: str = ""
    component: str = ""
    subject_type: str = ""
    subject_id: str = ""
    value: Decimal | None = None
    query: str = ""
    results: int | None = None
    position: int | None = None
    props: dict[str, Any] = field(default_factory=dict)
    bot: bool = False


@dataclass
class Session:
    id: UUID
    visitor: UUID
    key: str
    started_at: datetime
    last_seen_at: datetime
    entry_route: str = ""
    last_route: str = ""
    page_views: int = 0
    events: int = 0
    device: str = ""
    browser: str = ""
    os: str = ""
    language: str = ""
    bot: bool = False


@dataclass
class Link:
    """A browser seen signed in as a person: how browsing before sign-in joins their history, and is erased with it."""

    visitor: UUID
    person_id: UUID
    key: str
    first_at: datetime
    last_at: datetime


@dataclass
class Consent:
    person_id: UUID
    level: str
    at: datetime


@dataclass
class ItemDay:
    """What happened to one thing on one day, in one place."""

    day: date
    subject_type: str
    subject_id: str
    container_id: UUID | None
    counts: dict[str, int] = field(default_factory=dict)  # by kind
    visitors: int = 0
    revenue: Decimal = Decimal("0")


@dataclass
class SearchDay:
    day: date
    container_id: UUID | None
    query: str
    searches: int = 0
    zero_results: int = 0
    clicks: int = 0


@dataclass
class Pair:
    """Two things people take together: viewed in one session, or bought by the same person."""

    subject_type: str
    a: str
    b: str
    kind: str
    score: float = 0.0


@dataclass
class Experiment:
    id: UUID
    code: str
    name: str
    variants: list[dict[str, Any]]  # [{"code": "a", "weight": 50}, ...]
    active: bool = True
    created_at: datetime | None = None
