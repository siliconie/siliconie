"""What a test payment does, chosen by the last three digits of the number it is for:

- ``000``: refused at once (declined), as for an unknown number;
- ``111``: fails, as when the payer says no on their phone;
- ``222``: never answered, so the payment waits until it expires;
- anything else: succeeds.

The outcome rides in the payment's provider reference, so a later check gives the same answer."""
from __future__ import annotations

SUCCEED, FAIL, DECLINE, SILENT = "ok", "fail", "decline", "silent"
NOW, LATER = "now", "later"  # when a payment that will be answered is: at once, or at the first check
ENDINGS = {"000": DECLINE, "111": FAIL, "222": SILENT}
PREFIX = "test"


def outcome_of(account: str) -> str:
    digits = "".join(c for c in account if c.isdigit())
    return ENDINGS.get(digits[-3:], SUCCEED)


def reference(outcome: str, ours: str) -> str:
    return f"{PREFIX}-{outcome}-{ours[:20]}"


def outcome_in(reference_: str) -> str:
    """The outcome a reference was made with; empty for one this provider did not make."""
    parts = reference_.split("-")
    if len(parts) == 3 and parts[0] == PREFIX and parts[1] in (SUCCEED, FAIL, DECLINE, SILENT):
        return parts[1]
    return ""
