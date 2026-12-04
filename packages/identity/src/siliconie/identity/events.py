"""Identity's events. They carry ids and method names, never identifiers, codes or secrets."""
from uuid import UUID

from siliconie.kernel import event


@event("identity.person.registered")
class PersonRegistered:
    person: UUID


@event("identity.person.signed_in")
class SignedIn:
    person: UUID
    session: UUID
    methods: tuple[str, ...]
    assurance: int


@event("identity.person.signed_out")
class SignedOut:
    person: UUID
    session: UUID


@event("identity.identifier.verified")
class IdentifierVerified:
    person: UUID
    identifier: UUID
    kind: str


@event("identity.credential.changed")
class CredentialChanged:
    person: UUID
    method: str
    change: str  # "set", "removed" or "reset"


@event("identity.person.locked")
class PersonLocked:
    person: UUID


@event("identity.person.unlocked")
class PersonUnlocked:
    person: UUID


@event("identity.account.closed")
class AccountClosed:
    person: UUID


@event("identity.api_key.issued")
class ApiKeyIssued:
    service_account: UUID
    key: UUID


@event("identity.api_key.revoked")
class ApiKeyRevoked:
    service_account: UUID
    key: UUID


ALL = [PersonRegistered, SignedIn, SignedOut, IdentifierVerified, CredentialChanged, PersonLocked, PersonUnlocked,
       AccountClosed, ApiKeyIssued, ApiKeyRevoked]
