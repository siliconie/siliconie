"""Flutterwave's rules, free of Django and of the network: the account a place uses, numbers and networks as
Flutterwave wants them, the bodies of its requests, and what its answers and webhooks say.

From Flutterwave's v4 API (developer.flutterwave.com): an OAuth2 client-credentials token; a charge is made of a
customer (``/customers``), a payment method (``/payment-methods``, of type ``mobile_money``) and the charge itself
(``/charges``), whose ``reference`` is ours; a payout is a direct transfer (``/direct-transfers``). Each write
carries ``X-Idempotency-Key``. A webhook is signed: base64 HMAC-SHA256 of the raw body with the secret hash, in
the header ``flutterwave-signature``.

Cards go through Flutterwave's hosted checkout, which its v4 documentation still serves from the v3 API with the
account's secret key: ``POST /v3/payments`` under our id as ``tx_ref`` answers ``data.link``, the page where the
payer pays. Flutterwave's own id for the payment comes in its ``charge.completed`` webhook, which carries the
secret hash as ``verif-hash``; the payment is then verified at ``/v3/transactions/{id}/verify``: its status,
``tx_ref``, currency and amount must all match.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

SANDBOX = "https://developersandbox-api.flutterwave.com"
TOKEN_URL = "https://idp.flutterwave.com/realms/flutterwave/protocol/openid-connect/token"
CUSTOMERS, METHODS, CHARGES, TRANSFERS = "/customers", "/payment-methods", "/charges", "/direct-transfers"
STANDARD = "https://api.flutterwave.com"
CHECKOUT_PATH, VERIFY_PATH = "/v3/payments", "/v3/transactions/{id}/verify"
_THEIR_ID = re.compile(r"^[0-9]{1,20}$")

SUCCEEDED = {"succeeded", "successful", "completed"}
FAILED = {"failed", "declined", "cancelled", "canceled", "voided"}
# Flutterwave's names for Tanzania's networks, and the names people use.
NETWORKS = {"vodacom": "VODAFONE", "m-pesa": "VODAFONE", "mpesa": "VODAFONE", "vodafone": "VODAFONE",
            "airtel": "AIRTEL", "tigo": "TIGO", "yas": "TIGO", "mixx": "TIGO", "halotel": "HALOPESA",
            "halopesa": "HALOPESA"}
PREFIXES = {"74": "VODAFONE", "75": "VODAFONE", "76": "VODAFONE", "68": "AIRTEL", "69": "AIRTEL", "78": "AIRTEL",
            "65": "TIGO", "67": "TIGO", "71": "TIGO", "77": "TIGO", "61": "HALOPESA", "62": "HALOPESA"}
TZ = "255"
_OUR_ID = re.compile(r"^[0-9a-f]{32}$")


class BadNumber(ValueError):
    """Not a mobile number Flutterwave can take."""


class UnknownNetwork(ValueError):
    """No network was given, and the number does not tell."""


@dataclass(frozen=True)
class Account:
    """What a place uses Flutterwave with. ``client_secret`` is a secret: never log or show it."""

    client_id: str
    client_secret: str
    base_url: str = SANDBOX
    token_url: str = TOKEN_URL
    currencies: tuple[str, ...] = ("TZS",)
    payouts: bool = False
    email_domain: str = "example.com"
    redirect_url: str = ""
    cards: bool = False
    secret_key: str = ""  # the v3 secret key the hosted checkout takes; a secret: never log or show it
    standard_url: str = STANDARD
    checkout_minutes: int = 60

    @property
    def takes_cards(self) -> bool:
        return bool(self.cards and self.secret_key and self.standard_url.startswith("https://"))

    @property
    def complete(self) -> bool:
        return bool(self.client_id and self.client_secret and self.base_url.startswith("https://")
                    and self.token_url.startswith("https://"))


def phone(number: str) -> tuple[str, str]:
    """A mobile number as Flutterwave wants it: its country code and the rest. A number without one is
    Tanzanian; another country's must start with + and its code."""
    text = (number or "").strip()
    digits = re.sub(r"\D", "", text)
    if digits.startswith("0") and len(digits) == 10:
        digits = TZ + digits[1:]
    elif len(digits) == 9 and not text.startswith("+"):
        digits = TZ + digits
    if digits.startswith(TZ):
        if not re.fullmatch(r"255[67]\d{8}", digits):
            raise BadNumber(number)
        return TZ, digits[3:]
    if not text.startswith("+") or not 10 <= len(digits) <= 15:
        raise BadNumber(number)
    return digits[:3], digits[3:]


def network_of(given: str, country: str, local: str) -> str:
    if given:
        return NETWORKS.get(given.strip().lower(), given.strip().upper())
    if country == TZ and local[:2] in PREFIXES:
        return PREFIXES[local[:2]]
    raise UnknownNetwork(local)


def amount(value: Decimal) -> float | int:
    whole = value.to_integral_value()
    return int(whole) if whole == value else float(value)


def key(value: str) -> str:
    """Idempotency keys and references must be letters and digits, 12 to 255 of them."""
    return re.sub(r"[^A-Za-z0-9]", "", value)[:255].ljust(12, "0")


def customer(account: Account, our: str, country: str, local: str, name: str) -> dict[str, Any]:
    first, _, last = (name or "Customer").partition(" ")
    return {"email": f"{country}{local}+{our[-12:]}@{account.email_domain}",
            "name": {"first": first, "last": last or first}, "phone": {"country_code": country, "number": local}}


def method(country: str, network: str, local: str) -> dict[str, Any]:
    return {"type": "mobile_money", "mobile_money": {"country_code": country, "network": network,
                                                     "phone_number": local}}


def charge(account: Account, our: str, total: Decimal, currency: str, customer_id: str,
           method_id: str) -> dict[str, Any]:
    body: dict[str, Any] = {"reference": key(our), "amount": amount(total), "currency": currency,
                            "customer_id": customer_id, "payment_method_id": method_id, "meta": {"payment": our}}
    if account.redirect_url:
        body["redirect_url"] = account.redirect_url
    return body


def checkout(account: Account, our: str, total: Decimal, currency: str, email: str, name: str, phone: str,
             description: str, return_url: str) -> dict[str, Any]:
    """The hosted checkout a card charge starts with: cards only, under our id."""
    customer = {"email": email, "name": name or "Customer"}
    if phone:
        customer["phonenumber"] = customer["phone_number"] = phone  # its examples use both names
    body: dict[str, Any] = {"tx_ref": our, "amount": amount(total), "currency": currency, "customer": customer,
                            "payment_options": "card", "meta": {"payment": our},
                            "customizations": {"title": (description or "Payment")[:100]},
                            "configuration": {"session_duration": account.checkout_minutes}}
    if return_url or account.redirect_url:
        body["redirect_url"] = return_url or account.redirect_url
    return body


def checkout_link(answer: Any) -> str:
    link = str(data_of(answer).get("link") or "").strip()
    return link if link.startswith("https://") and len(link) <= 500 else ""


def their_id(value: Any) -> str:
    """Flutterwave's id for a hosted checkout payment: a number."""
    text = str(value or "").strip()
    return text if _THEIR_ID.match(text) else ""


def verified(data: Mapping[str, Any], our: str, total: Decimal, currency: str) -> bool | None:
    """What a verified hosted checkout payment says: True paid in full, False failed (or not ours to trust),
    None not yet. A payment for less, in another currency or under another reference never counts."""
    found = state_of(data)
    if found is not True:
        return found
    try:
        paid = Decimal(str(data.get("amount")))
    except ArithmeticError:
        return False
    return (str(data.get("tx_ref") or "") == our and str(data.get("currency") or "").upper() == currency.upper()
            and paid >= total)


def transfer(our: str, total: Decimal, currency: str, country: str, network: str, local: str, name: str,
             description: str) -> dict[str, Any]:
    first, _, last = (name or "Recipient").partition(" ")
    return {"action": "instant", "type": "mobile_money", "reference": key(our), "narration": description or "Payout",
            "payment_instruction": {
                "source_currency": currency, "destination_currency": currency,
                "amount": {"applies_to": "destination_currency", "value": amount(total)},
                "recipient": {"name": {"first": first, "last": last or first},
                              "mobile_money": {"network": network, "country": "TZ" if country == TZ else country,
                                               "msisdn": country + local}}}}


def data_of(answer: Any) -> dict[str, Any]:
    data = answer.get("data") if isinstance(answer, Mapping) else None
    return data if isinstance(data, dict) else {}


def message_of(answer: Any) -> str:
    if isinstance(answer, Mapping):
        error = answer.get("error")
        if isinstance(error, Mapping) and error.get("message"):
            return str(error["message"])[:200]
        return str(answer.get("message") or "")[:200]
    return str(answer or "")[:200]


def state_of(data: Mapping[str, Any]) -> bool | None:
    """What a charge or transfer says: True paid, False failed for good, None not yet."""
    state = str(data.get("status") or "").lower()
    return True if state in SUCCEEDED else False if state in FAILED else None


def failure_of(data: Mapping[str, Any]) -> str:
    processor = data.get("processor_response")
    if isinstance(processor, Mapping) and processor.get("message"):
        return str(processor["message"])[:200]
    return str(data.get("complete_message") or "Flutterwave says it failed.")[:200]


def hashed(secret: str, given: str) -> bool:
    """A hosted checkout webhook's ``verif-hash``: the secret hash itself."""
    return bool(secret and given) and hmac.compare_digest(secret.encode(), given.encode())


def signed(secret: str, body: bytes, signature: str) -> bool:
    if not (secret and signature):
        return False
    wanted = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(wanted.encode(), signature.encode())


def our_id(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if _OUR_ID.match(text) else ""
