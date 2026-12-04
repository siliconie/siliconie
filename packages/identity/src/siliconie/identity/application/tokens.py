"""A person's own access tokens, for scripts and tools."""
from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from siliconie.kernel import Context, Invalid, NotFound
from siliconie.kernel.ids import new_id

from ..domain import rules
from ..domain.codes import TOKEN_PREFIX
from ..domain.entities import Person, PersonalToken
from .events import PersonalTokenIssued, PersonalTokenRevoked
from .ports import as_invalid, now, store
from .sessions import issue_key


def issue(ctx: Context, person: Person, *, label: str, scopes: list[str], days: int,
          container: UUID | None) -> tuple[PersonalToken, str]:
    """A new token and the token itself, which is shown once. Scopes are required: a token does only what it was
    given, and never what needs the person signed in."""
    with as_invalid():
        chosen = rules.check_scopes(scopes, required=True)
    if any(s in rules.NEVER_WITH_A_TOKEN for s in chosen):
        raise Invalid(fields={"scopes": "not_for_tokens"})
    longest = int(ctx.settings("identity.personal_token.max_lifetime")) // 86400
    if not 1 <= days <= longest:
        raise Invalid(fields={"days": "out_of_range"})
    key, prefix, key_hash = issue_key(TOKEN_PREFIX)
    at = now()
    token = PersonalToken(id=new_id(), person_id=person.id, prefix=prefix, key_hash=key_hash, scopes=list(chosen),
                          label=label.strip()[:200], container_id=container, created_at=at,
                          expires_at=at + timedelta(days=days))
    store().personal_tokens.add(token)
    ctx.changed("personal_token", resource=person.id)
    ctx.emit(PersonalTokenIssued(person=person.id, token=token.id))
    return token, key


def of(person: Person) -> list[PersonalToken]:
    return store().personal_tokens.of(person.id)


def revoke(ctx: Context, person: Person, token_id: UUID) -> PersonalToken:
    token = store().personal_tokens.get(token_id, person.id)
    if token is None:
        raise NotFound()
    if token.revoked_at is None:
        token.revoked_at = now()
        store().personal_tokens.save(token)
        ctx.emit(PersonalTokenRevoked(person=person.id, token=token.id))
    ctx.changed("personal_token", resource=person.id)
    return token


def revoke_all(person_id: UUID) -> int:
    return store().personal_tokens.revoke_all(person_id, now())
