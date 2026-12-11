"""AzamPay's rules, free of Django and of the network: the account a place uses, phone numbers and networks as
AzamPay wants them, the bodies of its requests, and what its callbacks and answers say.

From AzamPay's API reference (developerdocs.azampay.co.tz, Tanzania API v1): a token from
``/AppRegistration/GenerateToken``; a mobile money charge at ``/azampay/mno/checkout``, whose ``externalId`` is
ours; a payout at ``/api/v1/azampay/disburse``, whose ``externalReferenceId`` is ours; the payout's state at
``/api/v1/azampay/transactionstatus``. A charge's callback carries ``utilityref`` (our id), a
``transactionstatus`` of ``success`` or ``failure``, and an RSA ``signature``; a payout's callback carries no
signature.

Payouts go to mobile wallets or bank accounts. A bank payout names the bank as AzamPay does (its bank list, at
``/api/v1/azampay/BankNames``, gives the names), with its own transfer type. AzamPay may require a payout to carry
a ``checksum``: Base64(RSA-PKCS#1 v1.5 encryption, with AzamPay's public key, of the SHA-512 of some of the
request's fields joined). Which fields, in which order, AzamPay agrees with each merchant at onboarding, so they
are settings. ``/api/v1/azampay/namelookup`` gives the name on an account before money goes to it, and
``/api/v1/azampay/checkbalance/<bank>`` the balance payouts draw on.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

SANDBOX_AUTH = "https://authenticator-sandbox.azampay.co.tz"
SANDBOX_CHECKOUT = "https://sandbox.azampay.co.tz"
SANDBOX_DISBURSEMENT = "https://api-disbursement-sandbox.azampay.co.tz"

TOKEN_PATH = "/AppRegistration/GenerateToken"
CHECKOUT_PATH = "/azampay/mno/checkout"
PUBLIC_KEY_PATH = "/azampay/v1/public-key"
DISBURSE_PATH = "/api/v1/azampay/disburse"
STATUS_PATH = "/api/v1/azampay/transactionstatus"
BANKS_PATH = "/api/v1/azampay/BankNames"
LOOKUP_PATH = "/api/v1/azampay/namelookup"
BALANCE_PATH = "/api/v1/azampay/checkbalance/"

# The networks AzamPay's checkout takes, and the names people also call them.
NETWORKS = ("Airtel", "Tigo", "Halopesa", "Azampesa", "Mpesa")
ALIASES = {"airtel": "Airtel", "tigo": "Tigo", "yas": "Tigo", "mixx": "Tigo", "halopesa": "Halopesa",
           "halotel": "Halopesa", "azampesa": "Azampesa", "mpesa": "Mpesa", "m-pesa": "Mpesa",
           "vodacom": "Mpesa"}
# Tanzanian prefixes, for a number given without its network.
PREFIXES = {"74": "Mpesa", "75": "Mpesa", "76": "Mpesa", "68": "Airtel", "69": "Airtel", "78": "Airtel",
            "65": "Tigo", "67": "Tigo", "71": "Tigo", "77": "Tigo", "61": "Halopesa", "62": "Halopesa"}

INTERNATIONAL, LOCAL = "international", "local"  # 255712345678, or 0712345678
_OUR_ID = re.compile(r"^[0-9a-f]{32}$")


class BadNumber(ValueError):
    """Not a Tanzanian mobile number."""


class UnknownNetwork(ValueError):
    """No network was given, and the number does not tell."""


@dataclass(frozen=True)
class Account:
    """What a place uses AzamPay with. ``client_secret`` and ``api_key`` are secrets: never log or show them."""

    app_name: str
    client_id: str
    client_secret: str
    auth_url: str = SANDBOX_AUTH
    checkout_url: str = SANDBOX_CHECKOUT
    disbursement_url: str = SANDBOX_DISBURSEMENT
    api_key: str = ""
    number_format: str = INTERNATIONAL
    payout_account: str = ""  # the account payouts are paid from
    payout_name: str = ""
    payout_bank: str = "azampesa"
    transfer_type: str = "internal"
    bank_transfer_type: str = ""  # the transfer type for a payout to a bank; empty: no bank payouts
    checksum_key: str = ""  # AzamPay's public key for the checksum: a PEM, or its base64 body
    checksum_fields: tuple[str, ...] = ()  # the request's fields the checksum is over, in order; empty: none
    checksum_separator: str = ""

    @property
    def complete(self) -> bool:
        return bool(self.app_name and self.client_id and self.client_secret and self.auth_url.startswith("https://")
                    and self.checkout_url.startswith("https://"))

    @property
    def pays_out(self) -> bool:
        return self.complete and bool(self.payout_account and self.disbursement_url.startswith("https://"))

    @property
    def pays_banks(self) -> bool:
        return self.pays_out and bool(self.bank_transfer_type)

    @property
    def signs(self) -> bool:
        return bool(self.checksum_fields)


class BadBank(ValueError):
    """A bank payout without a bank, an account number or the payee's name."""


class BadChecksum(ValueError):
    """The checksum's settings do not fit the request."""


def national(number: str) -> str:
    """The nine digits after 0 or 255 in a Tanzanian mobile number."""
    digits = re.sub(r"\D", "", number or "")
    if digits.startswith("255") and len(digits) == 12:
        digits = digits[3:]
    elif digits.startswith("0") and len(digits) == 10:
        digits = digits[1:]
    if not re.fullmatch(r"[67][0-9]{8}", digits):
        raise BadNumber(number)
    return digits


def phone(number: str, form: str = INTERNATIONAL) -> str:
    rest = national(number)
    return f"0{rest}" if form == LOCAL else f"255{rest}"


def network_of(network: str, number: str) -> str:
    """AzamPay's name for the network: the one given, or the one the number's prefix belongs to."""
    if network:
        name = ALIASES.get(network.strip().lower())
        if name is None:
            raise UnknownNetwork(network)
        return name
    name = PREFIXES.get(national(number)[:2])
    if name is None:
        raise UnknownNetwork(number)
    return name


def amount(value: Decimal) -> int | float:
    """An amount as AzamPay's JSON takes it: a whole number when it is one."""
    return int(value) if value == value.to_integral_value() else float(value)


def checkout(external_id: str, value: Decimal, currency: str, number: str, network: str,
             form: str = INTERNATIONAL) -> dict[str, Any]:
    return {"accountNumber": phone(number, form), "amount": amount(value), "currency": currency,
            "externalId": external_id, "provider": network_of(network, number)}


def bank_destination(bank: str, number: str, name: str, currency: str) -> dict[str, Any]:
    bank, number, name = (bank or "").strip(), re.sub(r"\s", "", number or ""), " ".join((name or "").split())
    if not bank or not number or not name:
        raise BadBank(bank)
    return {"countryCode": "TZ", "fullName": name[:100], "bankName": bank, "accountNumber": number,
            "currency": currency}


def disbursement(account: Account, external_id: str, value: Decimal, currency: str, number: str, network: str,
                 name: str, remarks: str, at: float | None = None, *, to_bank: bool = False) -> dict[str, Any]:
    if to_bank:
        destination, kind = bank_destination(network, number, name, currency), account.bank_transfer_type
    else:
        destination = {"countryCode": "TZ", "fullName": name or phone(number, account.number_format),
                       "bankName": network_of(network, number).lower(),
                       "accountNumber": phone(number, account.number_format), "currency": currency}
        kind = account.transfer_type
    return {
        "source": {"countryCode": "TZ", "fullName": account.payout_name or account.app_name,
                   "bankName": account.payout_bank, "accountNumber": account.payout_account, "currency": currency},
        "destination": destination,
        "transferDetails": {"type": kind, "amount": amount(value),
                            "dateInEpoch": int(at if at is not None else time.time())},
        "externalReferenceId": external_id,
        "remarks": remarks[:100],
    }


def checksum_fields(text: str) -> tuple[str, ...]:
    """The checksum's fields from a setting such as ``source.accountNumber,transferDetails.amount``."""
    return tuple(f.strip() for f in (text or "").split(",") if f.strip())


def signing_string(body: Mapping[str, Any], fields: tuple[str, ...], separator: str = "") -> str:
    """What the checksum is over: the fields' values, in order, as they are sent."""
    values = []
    for path in fields:
        node: Any = body
        for part in path.split("."):
            if not isinstance(node, Mapping) or part not in node:
                raise BadChecksum(path)
            node = node[part]
        if isinstance(node, float) and node.is_integer():
            node = int(node)
        values.append("" if node is None else str(node))
    return separator.join(values)


def _items(answer: Any) -> list[Any]:
    data = answer.get("data", answer.get("banks", answer)) if isinstance(answer, Mapping) else answer
    return data if isinstance(data, list) else []


def banks_of(answer: Any) -> list[dict[str, str]]:
    """The banks in AzamPay's bank list: what to send as ``bankName``, and a name to show."""
    found = []
    for item in _items(answer):
        if isinstance(item, Mapping):
            code = next((str(item[k]) for k in ("bankName", "bankCode", "code", "name") if item.get(k)), "")
            label = next((str(item[k]) for k in ("displayName", "bankFullName", "fullName", "name", "bankName")
                          if item.get(k)), code)
        else:
            code = label = str(item or "")
        if code:
            found.append({"code": code[:60], "name": label[:100]})
    return found


def looked_up(answer: Any) -> str:
    """The name on an account, from a name lookup's answer; empty when AzamPay found none."""
    if not isinstance(answer, Mapping):
        return ""
    data = answer.get("data")
    for source in (data if isinstance(data, Mapping) else {}, answer):
        for key in ("name", "accountName", "fullName"):
            if isinstance(source.get(key), str) and source[key].strip():
                return " ".join(source[key].split())[:100]
    return ""


def balance_of(answer: Any) -> Decimal | None:
    """The balance in a balance answer, when it gives one."""
    if not isinstance(answer, Mapping):
        return None
    data = answer.get("data")
    for source in (data if isinstance(data, Mapping) else {}, answer):
        for key in ("balance", "availableBalance", "amount"):
            if source.get(key) not in (None, ""):
                try:
                    return Decimal(str(source[key]))
                except ArithmeticError:
                    return None
    return None


def token_of(answer: Mapping[str, Any]) -> tuple[str, int]:
    """The access token in a token answer, and for how many seconds to keep it (until two minutes before it
    expires, and an hour at most)."""
    data = answer.get("data") if isinstance(answer, Mapping) else None
    token = data.get("accessToken") if isinstance(data, Mapping) else None
    if not isinstance(token, str) or not token:
        raise ValueError("no access token")
    keep = 3600
    expire = data.get("expire")
    if isinstance(expire, str) and expire:
        from datetime import datetime, timezone

        try:
            ends = datetime.fromisoformat(expire.replace("Z", "+00:00"))
            if ends.tzinfo is None:
                ends = ends.replace(tzinfo=timezone.utc)
            keep = min(keep, int((ends - datetime.now(timezone.utc)).total_seconds()) - 120)
        except ValueError:
            pass
    return token, max(keep, 0)


def succeeded(status: Any) -> bool | None:
    """``success`` or ``failure``, as AzamPay spells them; None when it says neither."""
    text = str(status or "").strip().lower()
    if text in ("success", "successful", "succeeded", "completed"):
        return True
    if text in ("failure", "failed", "fail", "rejected", "cancelled"):
        return False
    return None


def our_id(*candidates: Any) -> str:
    """Payments' id among a callback's references: 32 hex digits."""
    for value in candidates:
        text = str(value or "").strip().lower().replace("-", "")
        if _OUR_ID.match(text):
            return text
    return ""


def signed_texts(body: Mapping[str, Any]) -> list[bytes]:
    """What a checkout callback's signature may be over: AzamPay's reference says utilityref then
    externalreference; some of its clients also add transactionstatus and operator."""
    parts = [str(body.get(k) or "") for k in ("utilityref", "externalreference", "transactionstatus", "operator")]
    return [(parts[0] + parts[1]).encode(), "".join(parts).encode()]


def status_of(answer: Mapping[str, Any]) -> bool | None:
    """What a payout's status answer says: True, False, or None while it is in process."""
    if not isinstance(answer, Mapping):
        return None
    data = answer.get("data")
    for source in (data if isinstance(data, Mapping) else {}, answer):
        for key in ("transactionStatus", "transactionstatus", "status"):
            found = succeeded(source.get(key))
            if found is not None:
                return found
    return None
