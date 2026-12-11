"""Signed, short-lived links to a file's bytes. The link is the permission: whoever holds it may send the bytes
of one upload, or fetch one file, until it expires."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from siliconie.kernel.vault import sign, verify

PURPOSE = "storage.link"
PUT, GET = "put", "get"


@dataclass(frozen=True)
class Claim:
    op: str
    file: UUID
    container: UUID
    expires: int  # seconds since 1970
    inline: bool


def make(op: str, file_id: UUID, container_id: UUID, expires: int, inline: bool = False) -> str:
    data = f"{op}.{file_id.hex}.{container_id.hex}.{int(expires)}.{int(inline)}"
    return f"{data}~{sign(PURPOSE, data.encode())}"


def read(token: str, op: str, at: float) -> Claim | None:
    """What a link allows, or None when it is forged, for something else, or expired."""
    data, _, signature = token.partition("~")
    parts = data.split(".")
    if len(parts) != 5 or parts[0] != op or not signature:
        return None
    try:
        claim = Claim(op, UUID(hex=parts[1]), UUID(hex=parts[2]), int(parts[3]), parts[4] == "1")
    except ValueError:
        return None
    if claim.expires < at or not verify(PURPOSE, data.encode(), signature):
        return None
    return claim
