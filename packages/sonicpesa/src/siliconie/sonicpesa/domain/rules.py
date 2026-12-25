"""SonicPesa's public API, as its documentation and SDKs describe it (https://sonicpesa.com/docs): JSON over HTTPS
to ``<base>/<operation>``, with ``Authorization: Key <api key>`` and the business's id in ``Siliconie-Container``.
Every money call carries the caller's own reference and an ``Idempotency-Key``, so a retry never pays twice. A
transaction's ``status`` is ``sent`` (or ``pending``) until it ``succeeded`` or ``failed``. Callbacks name the
transaction by its reference; they are signed with the business's secret, which a platform serving many businesses
may not hold, so a callback only says something changed and the state is asked of SonicPesa."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

LIVE = "https://api.sonicpesa.com/api/v1/gateway"
COLLECT, PAY_OUT, REFUND, CHECK = ("gateway.payment.collect", "gateway.payment.pay_out", "gateway.payment.refund",
                                   "gateway.payment.check")
SUCCEEDED, FAILED = "succeeded", "failed"
REFERENCE_LENGTH = 64


@dataclass(frozen=True)
class Account:
    api_key: str
    business: str
    base_url: str = LIVE

    @property
    def complete(self) -> bool:
        return bool(self.api_key and self.business and self.base_url.startswith("https://"))


def headers(account: Account, operation: str, reference: str = "") -> dict[str, str]:
    out = {"Authorization": f"Key {account.api_key}", "Siliconie-Container": account.business,
           "User-Agent": "siliconie-sonicpesa"}
    if reference:
        out["Idempotency-Key"] = f"{operation}:{reference}"
    return out


def amount(value: Decimal) -> str:
    return str(Decimal(value).quantize(Decimal("0.01")))


def body(**values: Any) -> dict[str, Any]:
    return {k: v for k, v in values.items() if v not in (None, "")}


def payer(values: Any) -> dict[str, str]:
    """What a card checkout may need about the payer, passed on as given."""
    keys = ("name", "email", "phone", "address", "city", "region", "postcode", "country")
    return {k: str(values[k])[:200] for k in keys if isinstance(values, dict) and values.get(k)}


def page(url: Any) -> str:
    """SonicPesa's checkout page, if it gave one: only an https address is passed on to the payer."""
    text = str(url or "").strip()
    return text if text.startswith("https://") and len(text) <= 1000 else ""


def data(answer: Any) -> dict[str, Any]:
    """The ``data`` of an answer, or nothing."""
    if isinstance(answer, dict) and isinstance(answer.get("data"), dict):
        return answer["data"]
    return {}


def message(answer: Any) -> str:
    """What an error answer says, in a line."""
    if isinstance(answer, dict):
        err = answer.get("error") if isinstance(answer.get("error"), dict) else answer
        text = str(err.get("message") or err.get("detail") or err.get("code") or "")
        fields = err.get("fields")
        if isinstance(fields, dict) and fields:
            text = (text + " " + ", ".join(f"{k}: {v}" for k, v in fields.items())).strip()
        return text[:200]
    return str(answer or "")[:200]


def status(answer: Any) -> str:
    return str(data(answer).get("status") or "")


def callback_reference(raw: Any) -> str:
    """The reference a callback names, or nothing."""
    if not isinstance(raw, dict):
        return ""
    t = raw.get("transaction")
    return str(t.get("reference") or "") if isinstance(t, dict) else ""
