"""Which AzamPay account a place uses: the settings ``azampay.*`` and the secrets they point at. A place may set
its own, to take payments into its own AzamPay account."""
from __future__ import annotations

from typing import Any

from ..domain.rules import Account, checksum_fields


def _secret(ctx: Any, key: str) -> str:
    ref = ctx.settings(key)
    return str(ctx.secret(ref) or "") if ref else ""


def _text(ctx: Any, key: str) -> str:
    return str(ctx.settings(key) or "").strip()


def account_for(ctx: Any) -> Account | None:
    """The account here, or None when it is not set up."""
    account = Account(
        app_name=_text(ctx, "azampay.app_name"), client_id=_text(ctx, "azampay.client_id"),
        client_secret=_secret(ctx, "azampay.client_secret"), api_key=_secret(ctx, "azampay.api_key"),
        auth_url=_text(ctx, "azampay.auth_url").rstrip("/"),
        checkout_url=_text(ctx, "azampay.checkout_url").rstrip("/"),
        disbursement_url=_text(ctx, "azampay.disbursement_url").rstrip("/"),
        number_format=_text(ctx, "azampay.number_format"), payout_account=_text(ctx, "azampay.payout_account"),
        payout_name=_text(ctx, "azampay.payout_name"), payout_bank=_text(ctx, "azampay.payout_bank") or "azampesa",
        transfer_type=_text(ctx, "azampay.transfer_type") or "internal",
        bank_transfer_type=_text(ctx, "azampay.bank_transfer_type"), checksum_key=_text(ctx, "azampay.checksum_key"),
        checksum_fields=checksum_fields(_text(ctx, "azampay.checksum_fields")),
        checksum_separator=str(ctx.settings("azampay.checksum_separator") or ""))
    return account if account.complete else None


def callback_checks(ctx: Any) -> dict[str, str]:
    """What a callback must carry besides a valid signature, when the platform set it: a token in the hook's
    address (``?token=…``), and the user and password AzamPay was given for its callbacks."""
    return {"token": _secret(ctx, "azampay.callback_token"), "user": _text(ctx, "azampay.callback_user"),
            "password": _secret(ctx, "azampay.callback_password"), "public_key": _text(ctx, "azampay.public_key"),
            "checkout_url": _text(ctx, "azampay.checkout_url").rstrip("/")}
