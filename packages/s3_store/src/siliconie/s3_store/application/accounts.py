"""Which bucket a place keeps its files in: the settings ``s3_store.*`` and the secret they point at. A place may
set its own, to keep its files in its own bucket."""
from __future__ import annotations

from typing import Any

from ..domain.rules import Account, BadAccount, check


def account_for(ctx: Any) -> Account | None:
    """The account here, or None when it is not set up."""
    secret_ref = ctx.settings("s3_store.secret_key")
    secret = ctx.secret(secret_ref) if secret_ref else None
    try:
        return check(Account(endpoint=str(ctx.settings("s3_store.endpoint") or ""),
                             region=str(ctx.settings("s3_store.region") or ""),
                             bucket=str(ctx.settings("s3_store.bucket") or ""),
                             access_key=str(ctx.settings("s3_store.access_key") or ""),
                             secret_key=str(secret or ""),
                             path_style=bool(ctx.settings("s3_store.path_style"))))
    except BadAccount:
        return None
