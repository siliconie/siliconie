"""NEXT SMS's rules: phone numbers as it wants them, what its answers and delivery reports mean."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

BASE = "https://messaging-service.co.tz"
SEND = {  # api version -> path
    "v2": "/api/sms/v2/text/single",
    "v2-test": "/api/sms/v2/test/text/single",
    "v1": "/api/sms/v1/text/single",  # older accounts: username and password; it has no test address
}

# Status names of one recipient, from NEXT SMS's documentation.
DELIVERED = "DELIVERED"
WRONG_NUMBER = {"REJECTED_PREFIX_MISSING", "REJECTED_INVALID_DESTINATION"}
SENDER_REFUSED = {"REJECTED_SOURCE", "FAILED_SENDER"}
NO_CREDIT = {"FAILED_NOT_ENOUGH_CREDITS"}
FINAL_FAILURES = {"EXPIRED", "UNDELIVERABLE", "REJECTED", "SKIPPED", "UNKNOWN", "DELETED"}
PENDING, REJECTED, FAILED = "PENDING", "REJECTED", "FAILED"

_DIGITS = re.compile(r"\D")
_SENDER = re.compile(r"^[A-Za-z0-9 .\-]{1,11}$")


class WrongNumber(Exception):
    """NEXT SMS says the number can never get a message."""


class SenderRefused(Exception):
    """The sender name is not approved on this account (or on the person's network)."""


@dataclass(frozen=True)
class Answer:
    """What NEXT SMS said about the one recipient of a send."""

    message_id: str
    group: str
    status: str
    detail: str


def number(phone: str) -> str:
    """``+255712345678`` (as notifications keeps it) -> ``255712345678``. A local number such as
    ``0712345678`` becomes Tanzanian, as the old SonicPesa server did."""
    digits = _DIGITS.sub("", phone or "")
    if digits.startswith("0"):
        digits = "255" + digits.lstrip("0")
    return digits


def sender(value: str) -> str | None:
    """A sender name NEXT SMS can approve: up to 11 letters, digits, spaces, dots or dashes."""
    value = (value or "").strip()
    return value if _SENDER.match(value) else None


def answer(body: Any) -> Answer:
    """The first recipient's result in a send's answer (one message goes to one number). Raises ValueError when
    the answer is not one NEXT SMS gives."""
    found = (body or {}).get("messages") if isinstance(body, dict) else None
    if not found or not isinstance(found[0], dict):
        raise ValueError("no messages in the answer")
    first = found[0]
    status = first.get("status") or {}
    return Answer(message_id=str(first.get("messageId") or ""), group=str(status.get("groupName") or "").upper(),
                  status=str(status.get("name") or "").upper(), detail=str(status.get("description") or ""))


def judge(found: Answer) -> None:
    """Raise when the message was not taken: a wrong number, a refused sender, or anything else."""
    if found.status in WRONG_NUMBER:
        raise WrongNumber(found.status)
    if found.status in SENDER_REFUSED:
        raise SenderRefused(found.status)
    if found.group in (REJECTED, FAILED) or found.status in NO_CREDIT or not found.message_id:
        raise RuntimeError(f"NEXT SMS did not take the message ({found.status or found.group or 'no answer'})")


def report(body: Any) -> tuple[str, bool, str] | None:
    """A delivery report (``{"token", "messageId", "status", "id"}``) as (message id, delivered, detail); None
    while the message is still on its way, or for what is not a delivery report (a button reply)."""
    if not isinstance(body, dict) or "response" in body or not body.get("messageId"):
        return None
    raw = body.get("status")
    status = str((raw.get("name") if isinstance(raw, dict) else raw) or "").upper()
    if status == DELIVERED:
        return str(body["messageId"]), True, ""
    if status in FINAL_FAILURES or status.startswith(("REJECTED", "FAILED")):
        return str(body["messageId"]), False, status
    return None
