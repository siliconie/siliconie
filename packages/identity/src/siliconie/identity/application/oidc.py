"""Signing in with an OpenID Connect provider, and linking providers to an account.

The flow is the authorization code flow with PKCE. ``start`` makes a challenge holding the nonce and the sealed
code verifier, and answers with the provider's authorization URL; ``state`` names the challenge and carries a
random token whose digest only is kept. ``finish`` checks the state, exchanges the code with the client secret
from the secret store, and checks the ID token's signature against the provider's published keys and its claims
against the challenge. Accounts are linked by the provider's issuer and subject, never by an email address alone.
"""
from __future__ import annotations

import base64
from typing import Any
from uuid import UUID

from siliconie.kernel import (ConfigurationError, Conflict, Context, Contract, Forbidden, Invalid, Mode, NotFound,
                              Unauthenticated, contract, registry)
from siliconie.kernel.ids import new_id
from siliconie.kernel.vault import seal, unseal

from ..domain import oidc
from ..domain.codes import new_token
from ..domain.entities import EMAIL, Link, Person
from ..domain.errors import Rejected
from ..domain.identifiers import normalise
from . import challenges
from .events import CredentialChanged
from .ports import now, store
from .signin import after_factor, register

METHOD = "oidc"
DISCOVERY_SECONDS = 3600
SEAL_CONTEXT = "identity.oidc"


class ProviderError(Exception):
    """A provider could not be reached or answered with something unusable."""


@contract
class OidcClient(Contract):
    """Talks to OpenID Connect providers: discovery, the token endpoint, published keys, and checking an ID
    token's signature. Infrastructure brings the HTTP client; tests bring a fake."""

    name = "identity.oidc_client"
    mode = Mode.ONE

    def get_json(self, url: str) -> dict[str, Any]:
        """GET a JSON document. ProviderError when it cannot."""
        raise NotImplementedError

    def post_form(self, url: str, form: dict[str, str], headers: dict[str, str]) -> dict[str, Any]:
        """POST a form and read a JSON answer. ProviderError when it cannot."""
        raise NotImplementedError

    def verify_signature(self, id_token: str, jwks: dict[str, Any]) -> dict[str, Any]:
        """The token's claims when its signature is good with one of the keys. Rejected("id_token", code)
        otherwise; the code is "unknown_key" when no key matches, so the keys can be fetched again."""
        raise NotImplementedError


def client() -> OidcClient:
    return registry.one("identity.oidc_client")


# Providers ----------------------------------------------------------------------------------------------------

def providers(ctx: Any) -> list[oidc.Provider]:
    try:
        return oidc.parse_providers(ctx.settings("identity.oidc.providers") or [])
    except Rejected:
        raise ConfigurationError("identity.oidc.providers is not valid") from None


def provider(ctx: Any, name: str) -> oidc.Provider:
    for p in providers(ctx):
        if p.name == name:
            return p
    raise Invalid(fields={"provider": "not_offered"})


def offered(ctx: Any) -> list[dict[str, str]]:
    return [{"name": p.name, "label": p.label} for p in providers(ctx)]


def _cached(key: str, fetch: Any, refresh: bool = False) -> dict[str, Any]:
    cache = registry.one("kernel.cache")
    value = None if refresh else cache.get(key)
    if value is None:
        try:
            value = fetch()
        except ProviderError:
            raise Unauthenticated(code="provider_unavailable") from None
        cache.set(key, value, DISCOVERY_SECONDS)
    return value


def discovery(p: oidc.Provider) -> dict[str, Any]:
    doc = _cached(f"identity.oidc.discovery|{p.issuer}",
                  lambda: client().get_json(p.issuer + "/.well-known/openid-configuration"))
    if doc.get("issuer", "").rstrip("/") != p.issuer or not all(
            isinstance(doc.get(k), str) and doc[k].startswith("https://")
            for k in ("authorization_endpoint", "token_endpoint", "jwks_uri")):
        raise Unauthenticated(code="provider_unavailable")
    return doc


# Starting -----------------------------------------------------------------------------------------------------

def start(ctx: Context, name: str, redirect_uri: str, *, person: UUID | None = None) -> dict[str, Any]:
    """Begin signing in (or, with ``person``, linking): answers with the URL to send the browser to."""
    p = provider(ctx, name)
    if redirect_uri not in p.redirect_uris:
        raise Invalid(fields={"redirect_uri": "not_allowed"})
    doc = discovery(p)
    verifier, nonce, token = oidc.new_verifier(), new_token(), new_token()
    ch = challenges.new(ctx, "oidc_link" if person else "oidc", METHOD, person=person,
                        data={"provider": p.name, "redirect_uri": redirect_uri, "nonce": nonce})
    ch.data["verifier"] = seal(verifier.encode(), f"{SEAL_CONTEXT}|{ch.id}")
    challenges.set_code(ch, token)
    state = f"{ch.id}.{token}"
    return {"challenge": ch.id, "provider": p.name, "state": state,
            "url": oidc.authorization_url(doc["authorization_endpoint"], p, redirect_uri, state, nonce, verifier)}


# Finishing ----------------------------------------------------------------------------------------------------

def _challenge(ctx: Context, state: str, purposes: set[str]) -> Any:
    challenge_id, _, token = (state or "").partition(".")
    try:
        cid = UUID(challenge_id)
    except ValueError:
        raise Invalid(fields={"state": "invalid_or_expired"}) from None
    ch = challenges.load(cid, purposes)
    challenges.attempt(ctx, ch)
    if not challenges.code_matches(ch, token):
        raise challenges.failed()
    return ch


def _claims(ctx: Context, ch: Any, code: str) -> tuple[oidc.Provider, dict[str, Any]]:
    """Exchange the code and check the ID token; the provider and its claims."""
    p = provider(ctx, ch.data["provider"])
    doc = discovery(p)
    secret = ctx.secret(p.secret)
    if not secret:
        raise ConfigurationError(f"the client secret {p.secret} for provider {p.name} is not set")
    verifier = unseal(ch.data["verifier"], f"{SEAL_CONTEXT}|{ch.id}").decode()
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": ch.data["redirect_uri"],
            "code_verifier": verifier, "client_id": p.client_id}
    headers = {}
    if p.auth == "basic":
        pair = f"{p.client_id}:{secret}".encode()
        headers["Authorization"] = "Basic " + base64.b64encode(pair).decode()
    else:
        form["client_secret"] = secret
    try:
        answer = client().post_form(doc["token_endpoint"], form, headers)
    except ProviderError:
        raise challenges.failed() from None
    id_token = answer.get("id_token")
    if not isinstance(id_token, str):
        raise challenges.failed()
    claims = _signed(p, doc, id_token)
    try:
        oidc.check_claims(claims, issuer=p.issuer, client_id=p.client_id, nonce=ch.data["nonce"], at=now())
    except Rejected:
        raise challenges.failed() from None
    return p, claims


def _signed(p: oidc.Provider, doc: dict[str, Any], id_token: str) -> dict[str, Any]:
    for refresh in (False, True):  # keys rotate: fetch them again once when none matches
        jwks = _cached(f"identity.oidc.jwks|{p.issuer}", lambda: client().get_json(doc["jwks_uri"]), refresh)
        try:
            return client().verify_signature(id_token, jwks)
        except Rejected as exc:
            if exc.code != "unknown_key" or refresh:
                raise challenges.failed() from None
    raise challenges.failed()


def finish(ctx: Context, state: str, code: str) -> dict[str, Any]:
    """Finish signing in: the person linked to the provider account, or a new person when sign-up is open."""
    ch = _challenge(ctx, state, {"oidc"})
    p, claims = _claims(ctx, ch, code)
    s = store()
    link = s.links.find(p.issuer, claims["sub"])
    if link is not None:
        person = s.people.get(link.person_id)
        if person is None or not person.active:
            raise challenges.failed()
        link.last_used_at = now()
        s.links.save(link)
    else:
        person = _new_person(ctx, p, claims)
    ch.person_id = person.id
    return after_factor(ctx, ch, person, [METHOD])


def _new_person(ctx: Context, p: oidc.Provider, claims: dict[str, Any]) -> Person:
    email = oidc.verified_email(claims)
    value = None
    if email is not None:
        try:
            kind, value = normalise(email)
        except Rejected:
            value = None
        if value is not None and (kind != EMAIL or store().identifiers.find(value) is not None):
            # Someone has this address already. They link the provider from their account; an address alone
            # never joins a provider account to a person.
            raise Conflict(code="link_required")
    if not ctx.settings("identity.signup.open"):
        raise Forbidden(code="signup_closed")
    name = claims.get("name") if isinstance(claims.get("name"), str) else ""
    person, _ident = register(ctx, EMAIL if value else None, value, name, locale=ctx.locale or "en")
    _link(person.id, p, claims["sub"])
    return person


def _link(person_id: UUID, p: oidc.Provider, subject: str) -> Link:
    at = now()
    link = Link(id=new_id(), person_id=person_id, issuer=p.issuer, subject=subject, provider=p.name,
                created_at=at, last_used_at=at)
    store().links.add(link)
    return link


def finish_link(ctx: Context, person: Person, state: str, code: str) -> Link:
    """Finish linking a provider account to the signed-in person."""
    ch = _challenge(ctx, state, {"oidc_link"})
    if ch.person_id != person.id:
        raise challenges.failed()
    p, claims = _claims(ctx, ch, code)
    existing = store().links.find(p.issuer, claims["sub"])
    if existing is not None and existing.person_id != person.id:
        raise Conflict(code="linked_elsewhere")
    link = existing or _link(person.id, p, claims["sub"])
    challenges.used(ch)
    ctx.changed("links", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method=METHOD, change="set"))
    return link


def links(person: Person) -> list[Link]:
    return store().links.of(person.id)


def unlink(ctx: Context, person: Person, link_id: UUID) -> None:
    s = store()
    others = [k for k in s.links.of(person.id) if k.id != link_id]
    if s.credentials.get(person.id, "password") is None and not others:
        raise Conflict(code="last_method")
    if not s.links.remove(link_id, person.id):
        raise NotFound()
    ctx.changed("links", resource=person.id)
    ctx.emit(CredentialChanged(person=person.id, method=METHOD, change="removed"))
