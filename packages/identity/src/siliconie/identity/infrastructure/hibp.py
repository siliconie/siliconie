"""Have I Been Pwned's range API, for the breached-password check."""
from __future__ import annotations

import hashlib
import logging
import urllib.request

from siliconie.kernel import plugin

from ..application.passwords import BreachedPasswords

log = logging.getLogger("siliconie.identity")


@plugin("hibp", default=True)
class PwnedPasswordsRange(BreachedPasswords):
    """Only the first five characters of the password's SHA-1 leave the server. When the service cannot be
    reached, it gives no answer rather than blocking people."""

    url = "https://api.pwnedpasswords.com/range/"

    def breached(self, password: str) -> bool | None:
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
