"""Passwords: hashed with Argon2id, checked against the length rule and, unless turned off, against known
breaches. The breach check is a contract, so an install can bring its own list or none."""
from __future__ import annotations

import hashlib
import logging
from functools import lru_cache

from django.contrib.auth.hashers import check_password, make_password

from siliconie.kernel import Contract, Invalid, Mode, contract, plugin, registry

log = logging.getLogger("siliconie.identity")

HASHER = "argon2"


@contract
class BreachedPasswords(Contract):
    """Says whether a password is known from a breach. FIRST mode: the first answer that is not None wins; with
    no answer the password is accepted."""

    name = "identity.breached_passwords"
    mode = Mode.FIRST

    def breached(self, password: str) -> bool | None:
        raise NotImplementedError


@plugin("hibp", default=True)
class PwnedPasswordsRange(BreachedPasswords):
    """Have I Been Pwned's range API: only the first five characters of the password's SHA-1 leave the server.
    When the service cannot be reached, it gives no answer rather than blocking people."""

    url = "https://api.pwnedpasswords.com/range/"

    def breached(self, password: str) -> bool | None:
        import urllib.request

        digest = hashlib.sha1(password.encode()).hexdigest().upper()  # noqa: S324 - the API's own scheme
        try:
            req = urllib.request.Request(self.url + digest[:5], headers={"Add-Padding": "true",
                                                                       "User-Agent": "siliconie-identity"})
            with urllib.request.urlopen(req, timeout=3) as resp:  # noqa: S310 - fixed https URL
                body = resp.read().decode()
        except OSError as exc:
            log.warning("the breached-password check was skipped: %s", type(exc).__name__)
            return None
        for line in body.splitlines():
            suffix, _, count = line.partition(":")
            if suffix.strip() == digest[5:] and count.strip() not in ("", "0"):
                return True
        return False


def check_policy(ctx, password: str, field: str = "password") -> None:
    if not isinstance(password, str) or len(password) < int(ctx.settings("identity.password.min_length")):
        raise Invalid(fields={field: "too_short"})
    if len(password) > 1024:
        raise Invalid(fields={field: "too_long"})
    if ctx.settings("identity.password.check_breached"):
        for checker in registry.active("identity.breached_passwords"):
            answer = checker.breached(password)
            if answer is not None:
                if answer:
                    raise Invalid(fields={field: "breached"})
                break


def hash_password(password: str) -> str:
    return make_password(password, hasher=HASHER)


def matches(password: str, encoded: str | None) -> bool:
    """Check a password. With no stored hash, a dummy one is checked, so the answer takes as long either way."""
    if not encoded:
        check_password(password, _dummy())
        return False
    return check_password(password, encoded)


@lru_cache(maxsize=1)
def _dummy() -> str:
    return make_password("siliconie-identity-dummy-password", hasher=HASHER)
