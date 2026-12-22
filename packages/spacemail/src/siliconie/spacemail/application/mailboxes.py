"""Finding the Spacemail mailbox for the place a message comes from."""
from __future__ import annotations

from typing import Any

from ..domain import rules

MAILBOX, NAME, PASSWORD = "spacemail.mailbox", "spacemail.from_name", "spacemail.password"
HOST, PORT, SECURITY = "spacemail.host", "spacemail.port", "spacemail.security"


def mailbox_for(ctx: Any) -> rules.Mailbox | None:
    """The mailbox set here (a place may use its own), or None while its address or password is missing."""
    address = rules.address(ctx.settings(MAILBOX) or "")
    ref = ctx.settings(PASSWORD)
    password = ctx.secret(ref) if ref and address else None
    if not address or not password:
        return None
    return rules.Mailbox(host=(ctx.settings(HOST) or rules.HOST).strip(), port=int(ctx.settings(PORT) or rules.PORT),
                         security=ctx.settings(SECURITY) or rules.SSL, address=address, password=password,
                         from_name=rules.name(ctx.settings(NAME) or ""))
