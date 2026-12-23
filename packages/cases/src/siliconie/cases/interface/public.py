"""What anyone may do, signed in or not: write to a place through its contact form (``cases.contact_form``)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, Limit, NotFound, command
from siliconie.kernel.isolation import system_context

from ..application import cases
from ..application.ports import refusals

WRITE_IN = "cases.contact"
LIMITS = (Limit(5, 3600, per="address"), Limit(200, 3600, per="operation"))


@dataclass
class Message:
    place: UUID
    name: str
    message: str
    email: str = ""
    phone: str = ""  # an email or a phone, to answer on
    company: str = ""
    subject: str = ""
    category: str = ""
    details: dict[str, Any] = field(default_factory=dict)  # anything the form asked beside: a date, a course
    website: str = ""  # left empty by people; a form that fills it in is a robot


@command("cases.contact", permission=WRITE_IN, anonymous=True, limits=LIMITS)
def contact(ctx: Context, data: Message) -> dict[str, Any]:
    """Send a message to a place. It becomes a case its staff answer, by email or phone."""
    if data.website:
        return {"received": True}  # a robot: say thank you and keep nothing
    signed_in = None if ctx.actor.anonymous or ctx.actor.system else ctx.actor.id
    try:
        with system_context(data.place) as there:
            if not there.settings("cases.contact_form"):
                raise Forbidden(code="contact_form_off")
            given = vars(data).copy()
            extra = given.pop("details") or {}
            if extra:
                lines = [f"{str(k)[:60]}: {str(v)[:500]}" for k, v in list(extra.items())[:20]]
                given["message"] = (data.message.strip() + "\n\n" + "\n".join(lines)).strip()
            with refusals():
                c = cases.contact(there, given, signed_in)
    except LookupError:
        raise NotFound(code="no_such_place") from None
    return {"received": True, "number": c.number}


OPERATIONS = [contact]
