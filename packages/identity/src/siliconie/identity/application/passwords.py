"""Passwords: checked against the length rule and, unless turned off, against known breaches. The breach check is
a contract, so an install can bring its own list or none; hashing is the ``identity.password_hasher`` port."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Contract, Invalid, Mode, contract, registry

from ..domain import rules
from .ports import as_invalid, hasher


@contract
class BreachedPasswords(Contract):
    """Says whether a password is known from a breach. FIRST mode: the first answer that is not None wins; with
    no answer the password is accepted."""

    name = "identity.breached_passwords"
    mode = Mode.FIRST

    def breached(self, password: str) -> bool | None:
        raise NotImplementedError


def check_policy(ctx: Any, password: str, field: str = "password") -> None:
    with as_invalid():
        rules.check_password(password, int(ctx.settings("identity.password.min_length")), field)
    if ctx.settings("identity.password.check_breached"):
        for checker in registry.active("identity.breached_passwords"):
            answer = checker.breached(password)
            if answer is not None:
                if answer:
                    raise Invalid(fields={field: "breached"})
                break


def hash_password(password: str) -> str:
    return hasher().hash(password)


def matches(password: str, encoded: str | None) -> bool:
    return hasher().check(password or "", encoded)
