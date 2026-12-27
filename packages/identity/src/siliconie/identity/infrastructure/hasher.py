"""Passwords hashed with Argon2id, through Django's hashers so imported hashes of other schemes still check."""
from __future__ import annotations

from functools import lru_cache

from django.contrib.auth.hashers import check_password, make_password

from siliconie.kernel import plugin

from ..application.ports import PasswordHasher

SCHEME = "argon2"


@plugin("argon2", default=True)
class Argon2Hasher(PasswordHasher):
    def hash(self, password: str) -> str:
        return make_password(password, hasher=SCHEME)

    def check(self, password: str, encoded: str | None) -> bool:
        if not encoded:
            check_password(password, _dummy())  # the same work as a real check
            return False
        try:
            return check_password(password, encoded)
        except ValueError:  # bcrypt refuses passwords over 72 bytes, or a hash it cannot read
            return False

    def current(self, encoded: str) -> bool:
        return (encoded or "").startswith(SCHEME)


@lru_cache(maxsize=1)
def _dummy() -> str:
    return make_password("siliconie-identity-dummy-password", hasher=SCHEME)
