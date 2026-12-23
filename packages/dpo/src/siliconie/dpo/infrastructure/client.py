"""Talking to DPO: one XML request at a time. The company token is never logged."""
from __future__ import annotations

import urllib.error
import urllib.request

from ..domain import rules
from ..domain.rules import Account

TIMEOUT = 30


class Failed(Exception):
    """DPO answered with an error, or not at all."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def request(url: str, xml: str) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=xml.encode(), method="POST",
                                 headers={"Content-Type": "application/xml; charset=utf-8",
                                          "Accept": "application/xml"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as answer:  # noqa: S310 - https by Account.complete
            return answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def send(account: Account, xml: str) -> dict[str, str]:
    status, raw = request(account.base_url, xml)
    if status != 200:
        raise Failed(status, "DPO did not answer")
    try:
        return rules.read(raw)
    except rules.Unreadable:
        raise Failed(status, "DPO's answer was not XML") from None
