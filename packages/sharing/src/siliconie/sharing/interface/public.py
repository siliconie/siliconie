"""What somebody holding a private link sees, signed in or not. Limited per address.

These are asked in any place, such as the app's own: the token says which thing it is for, wherever that is."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from siliconie.kernel import Context, Limit, command, query

from ..application import opening
from ..application.ports import refusals

OPEN = opening.OPEN  # only these operations use it, so anyone may
LOOK_LIMIT = (Limit(120, 60, per="address"),)


@dataclass
class Token:
    token: str


@command("sharing.open", permission=OPEN, anonymous=True, limits=LOOK_LIMIT)
def open_(ctx: Context, data: Token) -> dict[str, Any]:
    """Open a private link: what it is to, and when it ends. This counts as an opening."""
    with refusals():
        return opening.show(ctx, data.token)


@dataclass
class Read:
    token: str
    parts: list[str]


@query("sharing.read", permission=OPEN, anonymous=True, limits=LOOK_LIMIT)
def read(ctx: Context, data: Read) -> dict[str, Any]:
    """Up to 50 parts of what the link is to, by the ids that opening it gave."""
    with refusals():
        return {"parts": opening.parts(ctx, data.token, data.parts)}


@dataclass
class File:
    token: str
    part: str
    file: str


@query("sharing.file", permission=OPEN, anonymous=True, limits=LOOK_LIMIT)
def file(ctx: Context, data: File) -> dict[str, Any]:
    """A short-lived address of a file that a part names."""
    with refusals():
        return opening.file(ctx, data.token, data.part, data.file)


OPERATIONS = [open_, read, file]
