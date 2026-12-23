"""DPO Pay's rules, free of Django and of the network: the account a place uses, its XML requests, and what its
answers say.

From DPO's API3G v6 (secure.3gdirectpay.com/API/v6/), as SonicPesa's PHP backend used it: every request is an XML
document carrying the company token. ``createToken`` opens a transaction under our reference (``CompanyRef``) and
answers a ``TransToken``; the payer pays on DPO's page (``payv2.php?ID=<token>``) by card, or a mobile money
prompt is pushed to their phone with ``chargeTokenMobile``. ``verifyToken`` tells how it went: ``000`` paid,
``900`` not paid yet, ``901``-``904`` declined, cancelled or expired.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
from xml.etree import ElementTree
from xml.sax.saxutils import escape

LIVE = "https://secure.3gdirectpay.com/API/v6/"
PAY_PAGE = "https://secure.3gdirectpay.com/payv2.php"

PAID = "000"
NOT_YET = ("900",)  # "transaction not paid yet"
FAILED = ("901", "902", "903", "904")  # declined, data mismatch, expired, cancelled
PUSHED = ("000", "130")  # chargeTokenMobile: the prompt went out
REF_PREFIX = "sp"
_OUR_ID = re.compile(r"^sp_?([0-9a-f]{32})$")

# DPO names mobile money countries in full; payers say an ISO country code.
COUNTRIES = {"TZ": "tanzania", "KE": "kenya", "UG": "uganda", "RW": "rwanda", "ZM": "zambia", "GH": "ghana",
             "MW": "malawi", "CI": "ivorycoast", "CM": "cameroon", "SN": "senegal", "ZA": "southafrica",
             "NG": "nigeria", "MZ": "mozambique", "BW": "botswana", "ZW": "zimbabwe"}
CALLING = {"255": "TZ", "254": "KE", "256": "UG", "250": "RW", "260": "ZM", "233": "GH", "265": "MW",
           "225": "CI", "237": "CM", "221": "SN", "27": "ZA", "234": "NG", "258": "MZ", "267": "BW", "263": "ZW"}


class BadNumber(ValueError):
    """Not a mobile number DPO can push to."""


class Unreadable(ValueError):
    """DPO's answer is not XML."""


@dataclass(frozen=True)
class Account:
    company_token: str
    service_type: str
    base_url: str = LIVE
    pay_url: str = PAY_PAGE
    currencies: tuple[str, ...] = ("TZS",)
    mobile: bool = False
    country: str = "TZ"  # the country a local number without its code is in
    redirect_url: str = ""
    minutes: int = 60
    company_name: str = ""

    @property
    def complete(self) -> bool:
        return bool(self.company_token and self.service_type and self.base_url.startswith("https://")
                    and self.pay_url.startswith("https://"))


def ref_of(our_id: str) -> str:
    """Our reference at DPO for a payment: its id, after a prefix."""
    return f"{REF_PREFIX}{our_id}"


def our_id(ref: str) -> str:
    found = _OUR_ID.match((ref or "").strip().lower())
    return found.group(1) if found else ""


def amount(value: Any) -> str:
    return f"{Decimal(str(value)).quantize(Decimal('0.01'))}"


def _x(value: Any) -> str:
    return escape(str(value or ""), {'"': "&quot;", "'": "&apos;"})


def _split(name: str) -> tuple[str, str]:
    parts = (name or "").strip().split()
    if not parts:
        return "Customer", "SonicPesa"
    return parts[0][:50], (" ".join(parts[1:]) or parts[0])[:50]


def phone(account: str, country: str = "TZ") -> tuple[str, str]:
    """A payer's number as DPO wants it, digits with the country code, and the country it is in."""
    digits = re.sub(r"[^0-9]", "", account or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        code = next((c for c, iso in CALLING.items() if iso == country), "255")
        digits = code + digits[1:]
    for code in sorted(CALLING, key=len, reverse=True):
        if digits.startswith(code) and 9 <= len(digits) - len(code) <= 10:
            return digits, CALLING[code]
    raise BadNumber(account)


def create_token(account: Account, our: str, value: Any, currency: str, payer: Mapping[str, str],
                 description: str, return_url: str, when: str) -> str:
    first, last = _split(payer.get("name", ""))
    back = return_url or account.redirect_url
    return (
        '<?xml version="1.0" encoding="utf-8"?><API3G>'
        f"<CompanyToken>{_x(account.company_token)}</CompanyToken><Request>createToken</Request>"
        f"<Transaction><PaymentAmount>{amount(value)}</PaymentAmount>"
        f"<PaymentCurrency>{_x(currency.upper())}</PaymentCurrency><CompanyRef>{_x(ref_of(our))}</CompanyRef>"
        f"<RedirectURL>{_x(back)}</RedirectURL><BackURL>{_x(back)}</BackURL>"
        f"<CompanyRefUnique>1</CompanyRefUnique><PTL>{int(account.minutes)}</PTL><PTLtype>minutes</PTLtype>"
        f"<customerFirstName>{_x(first)}</customerFirstName><customerLastName>{_x(last)}</customerLastName>"
        f"<customerEmail>{_x(payer.get('email', ''))}</customerEmail>"
        f"<customerPhone>{_x(payer.get('phone', ''))}</customerPhone>"
        f"<customerCountry>{_x((payer.get('country') or account.country).upper()[:2])}</customerCountry>"
        "</Transaction><Services><Service>"
        f"<ServiceType>{_x(account.service_type)}</ServiceType>"
        f"<ServiceDescription>{_x((description or 'Payment ' + our[:8])[:200])}</ServiceDescription>"
        f"<ServiceDate>{_x(when)}</ServiceDate></Service></Services></API3G>")


def charge_mobile(account: Account, token: str, number: str, network: str, country: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?><API3G>'
        f"<CompanyToken>{_x(account.company_token)}</CompanyToken><Request>chargeTokenMobile</Request>"
        f"<TransactionToken>{_x(token)}</TransactionToken><PhoneNumber>{_x(number)}</PhoneNumber>"
        f"<MNO>{_x(network)}</MNO><MNOcountry>{_x(COUNTRIES.get(country, country.lower()))}</MNOcountry>"
        "</API3G>")


def verify_token(account: Account, token: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?><API3G>'
        f"<CompanyToken>{_x(account.company_token)}</CompanyToken><Request>verifyToken</Request>"
        f"<TransactionToken>{_x(token)}</TransactionToken></API3G>")


def read(text: str | bytes) -> dict[str, str]:
    """DPO's answer as a flat dict of its elements' text."""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        raise Unreadable("not XML") from None
    return {el.tag: (el.text or "").strip() for el in root.iter() if el is not root and len(el) == 0}


def page(account: Account, token: str) -> str:
    return f"{account.pay_url}?ID={token}"


@dataclass(frozen=True)
class Verified:
    result: str
    paid: bool
    failed: bool
    amount: Decimal | None
    currency: str
    explanation: str


def verified(answer: Mapping[str, str]) -> Verified:
    result = answer.get("Result", "")
    raw = answer.get("TransactionAmount") or answer.get("TransactionFinalAmount") or ""
    try:
        value = Decimal(raw).quantize(Decimal("0.01")) if raw else None
    except InvalidOperation:
        value = None
    return Verified(result=result, paid=result == PAID, failed=result in FAILED, amount=value,
                    currency=(answer.get("TransactionCurrency") or "").upper(),
                    explanation=answer.get("ResultExplanation", ""))
