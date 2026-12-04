"""Signing in with an OpenID Connect provider: provider settings, PKCE, the authorization URL, and the checks an
ID token's claims must pass. Signatures are checked by infrastructure, which holds the cryptography."""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlencode, urlsplit

from .errors import Rejected

LEEWAY = 60  # seconds of clock difference allowed with a provider
_NAME = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
_LOCAL = {"localhost", "127.0.0.1", "[::1]"}


@dataclass(frozen=True)
class Provider:
    """A provider people may sign in with. ``secret`` refers to the client secret in the kernel's secret store,
    such as ``secret://identity/oidc/google``; the secret itself is never a setting."""

    name: str
    issuer: str
    client_id: str
    secret: str
    redirect_uris: tuple[str, ...]
    label: str = ""
    scopes: tuple[str, ...] = ("openid", "email", "profile")
    auth: str = "post"  # how the client authenticates to the token endpoint: "post" or "basic"
    extra: dict[str, str] = field(default_factory=dict)  # added to the authorization URL, such as a "prompt"


def _https(url: str, *, local_ok: bool = False) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme == "https" and parts.netloc:
        return True
    return local_ok and parts.scheme == "http" and parts.hostname in {h.strip("[]") for h in _LOCAL}


def parse_provider(raw: Any) -> Provider:
    if not isinstance(raw, dict):
        raise Rejected("providers", "provider_expected")
    try:
        p = Provider(
            name=raw["name"], issuer=raw["issuer"].rstrip("/"), client_id=raw["client_id"], secret=raw["secret"],
            redirect_uris=tuple(raw["redirect_uris"]), label=raw.get("label", raw["name"]),
            scopes=tuple(raw.get("scopes", Provider.scopes)), auth=raw.get("auth", "post"),
            extra=dict(raw.get("extra", {})))
    except (KeyError, TypeError, AttributeError):
        raise Rejected("providers", "provider_expected") from None
    if not _NAME.match(p.name):
        raise Rejected("providers", "invalid_name")
    if not _https(p.issuer):
        raise Rejected("providers", "issuer_must_be_https")
    if not p.client_id or not str(p.secret).startswith("secret://"):
        raise Rejected("providers", "client_expected")
    if not p.redirect_uris or not all(_https(u, local_ok=True) for u in p.redirect_uris):
        raise Rejected("providers", "invalid_redirect_uri")
    if "openid" not in p.scopes or p.auth not in ("post", "basic"):
        raise Rejected("providers", "provider_expected")
    if any(k in {"client_id", "redirect_uri", "state", "nonce", "code_challenge", "response_type"} for k in p.extra):
        raise Rejected("providers", "provider_expected")
    return p


def parse_providers(raw: Any) -> list[Provider]:
    if not isinstance(raw, list):
        raise Rejected("providers", "list_expected")
    providers = [parse_provider(item) for item in raw]
    if len({p.name for p in providers}) != len(providers):
        raise Rejected("providers", "duplicate_name")
    return providers


# PKCE and the authorization URL -------------------------------------------------------------------------------

def new_verifier() -> str:
    return secrets.token_urlsafe(48)


def challenge_for(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def authorization_url(endpoint: str, provider: Provider, redirect_uri: str, state: str, nonce: str,
                      verifier: str) -> str:
    params = {**provider.extra, "response_type": "code", "client_id": provider.client_id,
              "redirect_uri": redirect_uri, "scope": " ".join(provider.scopes), "state": state, "nonce": nonce,
              "code_challenge": challenge_for(verifier), "code_challenge_method": "S256"}
    return endpoint + ("&" if "?" in endpoint else "?") + urlencode(params)


# ID token claims ----------------------------------------------------------------------------------------------

def check_claims(claims: dict[str, Any], *, issuer: str, client_id: str, nonce: str, at: datetime) -> None:
    """The checks OpenID Connect Core 3.1.3.7 asks of an ID token's claims, once its signature is good."""
    t = at.timestamp()
    if claims.get("iss") != issuer:
        raise Rejected("id_token", "wrong_issuer")
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if client_id not in audiences or (len(audiences) > 1 and claims.get("azp") != client_id):
        raise Rejected("id_token", "wrong_audience")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] + LEEWAY < t:
        raise Rejected("id_token", "expired")
    if not isinstance(claims.get("iat"), (int, float)) or claims["iat"] - LEEWAY > t:
        raise Rejected("id_token", "issued_in_the_future")
    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise Rejected("id_token", "wrong_nonce")
    if not isinstance(claims.get("sub"), str) or not 1 <= len(claims["sub"]) <= 255:
        raise Rejected("id_token", "no_subject")


def verified_email(claims: dict[str, Any]) -> str | None:
    """The email address the provider vouches for, or None. Only ``email_verified`` true counts."""
    email = claims.get("email")
    return email if isinstance(email, str) and claims.get("email_verified") is True else None
