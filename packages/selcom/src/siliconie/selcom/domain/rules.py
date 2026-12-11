"""Selcom's rules, free of Django and of the network: the account a place uses, numbers and ids as Selcom wants
them, how its requests are signed, their bodies, and what its answers say.

From Selcom's API (apigw.selcommobile.com, v1): a charge is an order (``/v1/checkout/create-order``) under our id,
then a push to the payer's wallet (``/v1/checkout/wallet-payment``), and its state at
``/v1/checkout/order-status``. A payout is a wallet cash-in (``/v1/walletcashin/process``). Every request is
signed: HMAC-SHA256, with the API secret, of ``timestamp=…`` and each signed field as ``&field=value``.
``resultcode`` ``000`` means done, ``111`` in progress.

A card charge is an order for cards only, with the payer's billing address, as Selcom refuses cards without one:
its answer's ``payment_gateway_url`` (base64, like every address in Selcom's API) is the page where the payer
pays, and they come back to the order's ``redirect_url``. The order's state tells how it went, as for mobile money.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

LIVE = "https://apigw.selcommobile.com"
ORDER_PATH = "/v1/checkout/create-order"
PUSH_PATH = "/v1/checkout/wallet-payment"
STATUS_PATH = "/v1/checkout/order-status"
CASH_IN_PATH = "/v1/walletcashin/process"

ORDER_FIELDS = "vendor,order_id,buyer_email,buyer_name,buyer_phone,amount,currency"
PUSH_FIELDS = "transid,order_id,msisdn"
STATUS_FIELDS = "order_id"
CASH_IN_FIELDS = "vendor,order_id,amount,currency,msisdn"

DONE, IN_PROGRESS = "000", "111"
ORDER_PREFIX, PAYOUT_PREFIX = "mc", "po"  # before our id, so Selcom's ids tell charges from payouts
SUCCEEDED = {"COMPLETED", "SUCCESS", "SUCCESSFUL"}
FAILED = {"CANCELLED", "CANCELED", "USERCANCELLED", "USERCANCELED", "REJECTED", "FAILED", "FAIL"}
_OUR_ID = re.compile(r"^(?:mc|po)_?([0-9a-f]{32})$")


class BadNumber(ValueError):
    """Not a Tanzanian mobile number."""


class MissingBilling(ValueError):
    """A card order without the billing details Selcom needs."""

    def __init__(self, fields: list[str]):
        super().__init__(", ".join(fields))
        self.fields = fields


@dataclass(frozen=True)
class Account:
    """What a place uses Selcom with. ``api_key`` and ``api_secret`` are secrets: never log or show them."""

    api_key: str
    api_secret: str
    vendor: str
    base_url: str = LIVE
    payouts: bool = False
    email_domain: str = "example.com"
    webhook_url: str = ""
    cards: bool = False  # Selcom turned cards on for the vendor
    checkout_minutes: int = 60  # how long the card page stays open

    @property
    def complete(self) -> bool:
        return bool(self.api_key and self.api_secret and self.vendor and self.base_url.startswith("https://"))


def phone(number: str) -> str:
    """A Tanzanian mobile number as Selcom wants it: 255712345678."""
    digits = re.sub(r"\D", "", number or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "255" + digits[1:]
    elif len(digits) == 9:
        digits = "255" + digits
    if not re.fullmatch(r"255[67]\d{8}", digits):
        raise BadNumber(number)
    return digits


def amount(value: Decimal) -> int:
    """Selcom takes shillings as a whole number."""
    return int(value.to_integral_value())


def order_id(our_id: str, payout: bool = False) -> str:
    return (PAYOUT_PREFIX if payout else ORDER_PREFIX) + our_id


def our_id(selcom_id: Any) -> str:
    found = _OUR_ID.match(str(selcom_id or "").strip().lower())
    return found.group(1) if found else ""


def signature(secret: str, timestamp: str, payload: Mapping[str, Any], fields: str) -> str:
    text = f"timestamp={timestamp}" + "".join(f"&{f}={payload.get(f, '')}" for f in fields.split(","))
    return base64.b64encode(hmac.new(secret.encode(), text.encode(), hashlib.sha256).digest()).decode()


def headers(account: Account, timestamp: str, payload: Mapping[str, Any], fields: str) -> dict[str, str]:
    return {"Authorization": "SELCOM " + base64.b64encode(account.api_key.encode()).decode(),
            "Digest-Method": "HS256", "Digest": signature(account.api_secret, timestamp, payload, fields),
            "Timestamp": timestamp, "Signed-Fields": fields}


def _b64(value: str) -> str:
    return base64.b64encode(value.encode()).decode()


def order(account: Account, our: str, total: Decimal, currency: str, number: str, name: str,
          description: str) -> dict[str, Any]:
    """The order a charge starts with. A payer without an email gets one of their own, from their number:
    Selcom keeps one customer per email."""
    return {"vendor": account.vendor, "order_id": order_id(our), "buyer_email": f"{number}@{account.email_domain}",
            "buyer_name": name or "Customer", "buyer_phone": number, "amount": amount(total), "currency": currency,
            "payment_methods": "MOBILEMONEYPULL", "webhook": _b64(account.webhook_url),
            "buyer_remarks": description or "Payment", "merchant_remarks": description or "Payment",
            "no_of_items": 1}


BILLING_NEEDED = ("name", "phone", "address", "city")


def card_order(account: Account, our: str, total: Decimal, currency: str, payer: Mapping[str, str], email: str,
               description: str, return_url: str) -> dict[str, Any]:
    """The order a card charge starts with: cards only, on Selcom's page, with the payer's billing address. The
    region is the city and the postcode 00000 unless the payer said; the country is Tanzania unless they said."""
    missing = [f for f in BILLING_NEEDED if not payer.get(f)]
    if missing:
        raise MissingBilling(missing)
    number = phone(payer["phone"])
    first, _, last = payer["name"].partition(" ")
    billing = {"firstname": first, "lastname": last or first, "address_1": payer["address"],
               "city": payer["city"], "state_or_region": payer.get("region") or payer["city"],
               "postcode_or_pobox": payer.get("postcode") or "00000", "country": payer.get("country") or "TZ",
               "phone": number}
    body = {"vendor": account.vendor, "order_id": order_id(our),
            "buyer_email": email or payer.get("email") or f"{number}@{account.email_domain}",
            "buyer_name": payer["name"], "buyer_phone": number, "amount": amount(total), "currency": currency,
            "payment_methods": "CARD", "billing": billing, "buyer_remarks": description or "Payment",
            "merchant_remarks": description or "Payment", "no_of_items": 1, "expiry": account.checkout_minutes}
    if account.webhook_url:
        body["webhook"] = _b64(account.webhook_url)
    if return_url:
        body["redirect_url"] = body["cancel_url"] = _b64(return_url)
    return body


def gateway_url(answer: Any) -> str:
    """The page where the payer pays an order: Selcom sends it base64, though its examples also show it plain."""
    data = answer.get("data") if isinstance(answer, Mapping) else None
    first = data[0] if isinstance(data, list) and data else data if isinstance(data, Mapping) else {}
    value = str((first or {}).get("payment_gateway_url") or "").strip()
    if value and not value.startswith("https://"):
        try:
            value = base64.b64decode(value + "=" * (-len(value) % 4), validate=True).decode().strip()
        except ValueError:
            return ""
    return value if value.startswith("https://") and len(value) <= 500 else ""


def push(our: str, number: str) -> dict[str, Any]:
    return {"transid": order_id(our), "order_id": order_id(our), "msisdn": number}


def cash_in(account: Account, our: str, total: Decimal, currency: str, number: str,
            description: str) -> dict[str, Any]:
    ref = order_id(our, payout=True)
    return {"vendor": account.vendor, "order_id": ref, "transid": ref, "reference": ref, "amount": amount(total),
            "currency": currency, "msisdn": number, "remarks": description or "Payout"}


def code_of(answer: Any) -> str:
    return str(answer.get("resultcode") or "") if isinstance(answer, Mapping) else ""


def message_of(answer: Any) -> str:
    if isinstance(answer, Mapping):
        return str(answer.get("message") or answer.get("result") or "")[:200]
    return str(answer or "")[:200]


def status_of(answer: Any) -> bool | None:
    """What an order's state says: True paid, False failed for good, None not yet."""
    if code_of(answer) != DONE:
        return None
    data = answer.get("data")
    first = data[0] if isinstance(data, list) and data else data if isinstance(data, Mapping) else {}
    state = str((first or {}).get("payment_status") or "").upper()
    return True if state in SUCCEEDED else False if state in FAILED else None


def hinted(body: Mapping[str, Any]) -> bool:
    """What a callback claims, which is never believed: payments asks Selcom."""
    state = str(body.get("payment_status") or body.get("result") or "").upper()
    return state in SUCCEEDED or code_of(body) == DONE and state not in FAILED
