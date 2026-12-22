"""Spacemail's rules: the mail server's defaults, what a mailbox address looks like, and the sender line."""
from __future__ import annotations

import re
from dataclasses import dataclass

HOST = "mail.spacemail.com"
PORT = 465
SSL, STARTTLS = "ssl", "starttls"

_ADDRESS = re.compile(r"^[^@\s<>\"]{1,64}@[^@\s<>]{1,255}\.[^@\s<>]{2,}$")
_NAME = re.compile(r"^[^<>\r\n\"]{1,100}$")


@dataclass(frozen=True)
class Mailbox:
    """Where mail is sent from: the server, and the mailbox that signs in to it."""

    host: str
    port: int
    security: str
    address: str
    password: str
    from_name: str = ""

    @property
    def sender(self) -> str:
        return f"{self.from_name} <{self.address}>" if self.from_name else self.address


def address(value: str) -> str | None:
    """A mailbox such as ``hello@bakery.co.tz``; None when it is empty or not an address."""
    value = (value or "").strip()
    return value if _ADDRESS.match(value) else None


def name(value: str) -> str:
    """The name shown beside the address; empty when it would break the header."""
    value = (value or "").strip()
    return value if _NAME.match(value) else ""
