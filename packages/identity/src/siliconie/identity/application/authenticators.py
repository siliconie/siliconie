"""Ways of proving who you are. Each is a plug-in for ``identity.authenticator``; which ones a container offers
is set by ``identity.methods.first`` and ``identity.methods.second``.

    @plugin("passkey")
    class Passkey(Authenticator):
        factors = frozenset({"first", "second"})
        ...
"""
from __future__ import annotations

from typing import Any, ClassVar
from uuid import UUID

from siliconie.kernel import Address, Conflict, Contract, Mode, contract, plugin, registry
from siliconie.kernel.delivery import send
from siliconie.kernel.ids import new_id
from siliconie.kernel.vault import seal, unseal

from ..domain import codes, totp
from ..domain.entities import EMAIL, PHONE, Challenge, Credential, Identifier, Person
from ..domain.identifiers import channel
from . import challenges
from .passwords import hash_password, matches
from .ports import digest, hasher, now, store


@contract
class Authenticator(Contract):
    name = "identity.authenticator"
    mode = Mode.EACH
    factors: ClassVar[frozenset[str]] = frozenset()  # "first", "second"

    @property
    def method(self) -> str:
        return self.plugin

    def enrolled(self, person: Person) -> bool:
        """Whether this person can prove themselves with this method."""
        raise NotImplementedError

    def begin(self, ctx: Any, challenge: Challenge) -> dict[str, Any]:
        """Start proving: send a code, for example. Returns what the client shows. ``challenge.person_id`` may be
        None when the identifier is unknown; the answer must look the same."""
        return {}

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        raise NotImplementedError


def authenticator(method: str) -> Authenticator | None:
    for a in registry.active("identity.authenticator"):
        if a.method == method:
            return a
    return None


def _credential(person_id: UUID | None, method: str) -> Credential | None:
    return None if person_id is None else store().credentials.get(person_id, method)


@plugin("password")
class PasswordAuthenticator(Authenticator):
    factors = frozenset({"first"})

    def enrolled(self, person: Person) -> bool:
        return _credential(person.id, "password") is not None

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        cred = _credential(challenge.person_id, "password")
        encoded = cred.data.get("hash") if cred else None
        ok = matches(proof, encoded)
        if ok and cred is not None and not hasher().current(encoded):
            cred.data = {"hash": hash_password(proof)}  # upgrade an imported hash
            store().credentials.save(cred)
        return ok


class _Code(Authenticator):
    """A six-digit code sent to a verified identifier of one kind."""

    kind: ClassVar[str] = ""
    factors = frozenset({"first", "second"})
    template = "identity.code"

    def _target(self, challenge: Challenge) -> Identifier | None:
        s = store()
        named = s.identifiers.get(challenge.identifier_id) if challenge.identifier_id else None
        if named is not None and named.kind == self.kind:
            return named if named.verified or challenge.purpose == "verify" else None
        if challenge.person_id is None:
            return None
        found = s.identifiers.of(challenge.person_id, kind=self.kind, verified=True)
        return found[0] if found else None

    def enrolled(self, person: Person) -> bool:
        return bool(store().identifiers.of(person.id, kind=self.kind, verified=True))

    def begin(self, ctx: Any, challenge: Challenge) -> dict[str, Any]:
        code = codes.new_code()
        challenges.set_code(challenge, code)
        target = self._target(challenge)
        if target is not None:
            send(ctx, Address(channel(self.kind), target.value), self.template, {"code": code}, sensitive=True)
        return {"sent": channel(self.kind)}

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        matched = challenges.code_matches(challenge, proof)
        return matched and self._target(challenge) is not None


@plugin("email_code")
class EmailCode(_Code):
    kind = EMAIL


@plugin("sms_code")
class SmsCode(_Code):
    kind = PHONE


TOTP_CONTEXT = "identity.totp"


@plugin("totp")
class AuthenticatorApp(Authenticator):
    factors = frozenset({"second"})

    def enrolled(self, person: Person) -> bool:
        return _credential(person.id, "totp") is not None

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        cred = _credential(challenge.person_id, "totp")
        return cred is not None and confirm_totp(cred, proof)


def start_totp(person_id: UUID) -> str:
    """A new, unconfirmed authenticator-app credential. Its secret is returned to be shown once."""
    s = store()
    s.credentials.remove(person_id, ["totp"], confirmed=False)
    if s.credentials.get(person_id, "totp", confirmed=None) is not None:
        raise Conflict(code="already_enrolled")
    secret = totp.new_secret()
    s.credentials.put(Credential(id=new_id(), person_id=person_id, method="totp", confirmed=False,
                                 created_at=now(),
                                 data={"sealed": seal(secret.encode(), f"{TOTP_CONTEXT}|{person_id}"),
                                       "last": -1}))
    return secret


def confirm_totp(cred: Credential, code: str) -> bool:
    secret = unseal(cred.data["sealed"], f"{TOTP_CONTEXT}|{cred.person_id}").decode()
    counter = totp.verify(secret, code, last_counter=int(cred.data.get("last", -1)))
    if counter is None:
        return False
    cred.data = {**cred.data, "last": counter}
    cred.last_used_at = now()
    store().credentials.save(cred)
    return True


def _recovery_hash(person_id: UUID, code: str) -> str:
    return digest("recovery", f"{person_id}|{code}")


@plugin("recovery_code")
class RecoveryCode(Authenticator):
    factors = frozenset({"second"})

    def enrolled(self, person: Person) -> bool:
        cred = _credential(person.id, "recovery_code")
        return cred is not None and bool(cred.data.get("hashes"))

    def prove(self, ctx: Any, challenge: Challenge, proof: str) -> bool:
        cred = _credential(challenge.person_id, "recovery_code")
        wanted = _recovery_hash(challenge.person_id, codes.typed_recovery_code(proof))
        if cred is None:
            return False
        hashes = list(cred.data.get("hashes", []))
        for h in hashes:
            if codes.same(h, wanted):
                hashes.remove(h)  # each code works once
                cred.data = {"hashes": hashes}
                cred.last_used_at = now()
                store().credentials.save(cred)
                return True
        return False


def new_recovery_codes(person_id: UUID) -> list[str]:
    """Replace a person's recovery codes; the new ones are returned to be shown once."""
    fresh = codes.new_recovery_codes()
    store().credentials.put(Credential(id=new_id(), person_id=person_id, method="recovery_code", created_at=now(),
                                       data={"hashes": [_recovery_hash(person_id, c) for c in fresh]}))
    return [codes.shown_recovery_code(c) for c in fresh]


PLUGINS = [PasswordAuthenticator, EmailCode, SmsCode, AuthenticatorApp, RecoveryCode]
