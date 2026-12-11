"""Vodacom M-Pesa's rules, free of Django and of the network: the account a place uses, numbers as M-Pesa wants
them, the bodies of its requests, and what its answers and callbacks say.

From the M-Pesa OpenAPI (openapi.m-pesa.com, IPG v2, market ``vodacomTZN``): a session from ``getSession/``,
whose id is then sent, encrypted with Vodacom's public key, as the bearer of every call; a charge is a C2B single
stage payment (``c2bPayment/singleStage/``), a payout a B2C payment (``b2cPayment/``), and a payment's state is
asked at ``queryTransactionStatus/``. Every request carries our id as ``input_ThirdPartyConversationID``.
``output_ResponseCode`` ``INS-0`` means accepted.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

HOST = "https://openapi.m-pesa.com"
SANDBOX, LIVE = "sandbox", "live"
SEGMENTS = {SANDBOX: "sandbox", LIVE: "openapi"}
SESSION_PATH = "getSession/"
C2B_PATH = "c2bPayment/singleStage/"
B2C_PATH = "b2cPayment/"
STATUS_PATH = "queryTransactionStatus/"

OK = "INS-0"
UNCLEAR = {"INS-1", "INS-9", "INS-16", "INS-23"}  # an internal error or a time-out: the money may still move
SUCCEEDED = {"completed", "success", "successful"}
FAILED = {"failed", "cancelled", "canceled", "declined", "expired", "rejected"}
REFERENCE_MAX = 20
DESCRIPTION_MAX = 256
_OUR_ID = re.compile(r"^[0-9a-f]{32}$")


class BadNumber(ValueError):
    """Not a Tanzanian mobile number."""


@dataclass(frozen=True)
class Account:
    """What a place uses M-Pesa with. ``api_key`` is a secret: never log or show it."""

    api_key: str
    public_key: str
    shortcode: str
    payout_shortcode: str = ""
    environment: str = SANDBOX
    market: str = "vodacomTZN"
    country: str = "TZN"
    origin: str = "*"
    host: str = HOST

    @property
    def complete(self) -> bool:
        return bool(self.api_key and self.public_key and self.shortcode and self.host.startswith("https://")
                    and self.environment in SEGMENTS)

    @property
    def base_url(self) -> str:
        return f"{self.host.rstrip('/')}/{SEGMENTS[self.environment]}/ipg/v2/{self.market}/"


def phone(number: str) -> str:
    """A Tanzanian mobile number as M-Pesa wants it: 255754123456."""
    digits = re.sub(r"\D", "", number or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "255" + digits[1:]
    elif len(digits) == 9:
        digits = "255" + digits
    if not re.fullmatch(r"255[67]\d{8}", digits):
        raise BadNumber(number)
    return digits


def amount(value: Decimal) -> str:
    """M-Pesa takes shillings as text, without cents when there are none."""
    whole = value.to_integral_value()
    return str(whole) if whole == value else f"{value:.2f}"


def our_id(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if _OUR_ID.match(text) else ""


def reference(our: str) -> str:
    """``input_TransactionReference`` must be short: the start of our id."""
    return our[:REFERENCE_MAX]


def c2b(account: Account, our: str, total: Decimal, currency: str, number: str, description: str) -> dict[str, str]:
    return {"input_Amount": amount(total), "input_Country": account.country, "input_Currency": currency,
            "input_CustomerMSISDN": number, "input_ServiceProviderCode": account.shortcode,
            "input_ThirdPartyConversationID": our, "input_TransactionReference": reference(our),
            "input_PurchasedItemsDesc": (description or "Payment")[:DESCRIPTION_MAX]}


def b2c(account: Account, our: str, total: Decimal, currency: str, number: str, description: str) -> dict[str, str]:
    return {"input_Amount": amount(total), "input_Country": account.country, "input_Currency": currency,
            "input_CustomerMSISDN": number, "input_ServiceProviderCode": account.payout_shortcode,
            "input_ThirdPartyConversationID": our, "input_TransactionReference": reference(our),
            "input_PaymentItemsDesc": (description or "Payout")[:DESCRIPTION_MAX]}


def code_of(answer: Any) -> str:
    return str(answer.get("output_ResponseCode") or "").strip().upper() if isinstance(answer, Mapping) else ""


def message_of(answer: Any) -> str:
    if isinstance(answer, Mapping):
        return str(answer.get("output_ResponseDesc") or "")[:200]
    return str(answer or "")[:200]


def their_id(answer: Any) -> str:
    """M-Pesa's own id for a payment, which its status query takes."""
    if not isinstance(answer, Mapping):
        return ""
    return str(answer.get("output_TransactionID") or answer.get("output_ConversationID") or "").strip()


def status_of(answer: Any) -> bool | None:
    """What a status answer says: True paid, False failed or reversed, None not yet (or not known)."""
    if code_of(answer) != OK:
        return None
    if str(answer.get("output_Reversed") or "").strip().lower() == "true":
        return False
    state = str(answer.get("output_ResponseTransactionStatus") or "").strip().lower()
    return True if state in SUCCEEDED else False if state in FAILED else None


def callback(body: Mapping[str, Any]) -> tuple[str, str, bool]:
    """Our id, M-Pesa's id, and what a callback claims (never believed: payments asks M-Pesa)."""
    theirs = str(body.get("input_TransactionID") or body.get("input_OriginalConversationID")
                 or body.get("input_ConversationID") or "").strip()
    return our_id(body.get("input_ThirdPartyConversationID")), theirs, str(body.get("input_ResultCode")) == OK
