"""What anyone may read, signed in or not: a place's live site, as last published."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Limit, NotFound, query
from siliconie.kernel.isolation import system_context

from ..application import reading
from ..application.ports import refusals

VIEW = "pages.view"
LIMITS = (Limit(600, 60, per="address"),)


@dataclass
class Front:
    place: UUID


@query("pages.public.site", permission=VIEW, anonymous=True, limits=LIMITS)
def public_site(ctx: Context, data: Front) -> dict[str, Any]:
    """A place's live site: its title, tagline and menu."""
    try:
        with system_context(data.place) as there, refusals():
            return reading.front(there)
    except LookupError:
        raise NotFound(code="no_such_site") from None


@dataclass
class Page:
    place: UUID
    path: str = ""  # such as "about/team"; empty for the home page


@query("pages.public.page", permission=VIEW, anonymous=True, limits=LIMITS)
def public_page(ctx: Context, data: Page) -> dict[str, Any]:
    """A page of a place's live site: its title, body, summary, picture and the pages under it."""
    try:
        with system_context(data.place) as there, refusals():
            return reading.page(there, data.path[:500])
    except LookupError:
        raise NotFound(code="no_such_site") from None


OPERATIONS = [public_site, public_page]
