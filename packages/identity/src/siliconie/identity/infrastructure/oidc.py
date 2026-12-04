"""Talking to OpenID Connect providers over HTTPS, and checking ID token signatures with ``cryptography``."""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from siliconie.kernel import plugin

from ..application.oidc import OidcClient, ProviderError
from ..domain.errors import Rejected

MAX_BYTES = 1 << 20

# Asymmetric algorithms only: "none" and the HMAC family are refused, so a token cannot be signed with a public key.
_ALGORITHMS: dict[str, tuple[str, Any]] = {
    "RS256": ("RSA", hashes.SHA256), "RS384": ("RSA", hashes.SHA384), "RS512": ("RSA", hashes.SHA512),
    "PS256": ("RSA", hashes.SHA256), "PS384": ("RSA", hashes.SHA384), "PS512": ("RSA", hashes.SHA512),
    "ES256": ("EC", hashes.SHA256), "ES384": ("EC", hashes.SHA384),
}
_CURVES = {"P-256": (ec.SECP256R1, 32), "P-384": (ec.SECP384R1, 48)}


def _b64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _int(text: str) -> int:
    return int.from_bytes(_b64(text), "big")


def _verify(alg: str, jwk: dict[str, Any], data: bytes, signature: bytes) -> bool:
    family, digest = _ALGORITHMS[alg]
    try:
        if family == "RSA":
            key = rsa.RSAPublicNumbers(_int(jwk["e"]), _int(jwk["n"])).public_key()
            if key.key_size < 2048:
                return False
            pad = (padding.PKCS1v15() if alg.startswith("RS")
                   else padding.PSS(mgf=padding.MGF1(digest()), salt_length=digest.digest_size))
            key.verify(signature, data, pad, digest())
        else:
            curve, size = _CURVES[jwk["crv"]]
            if len(signature) != 2 * size or (alg == "ES256") != (size == 32):
                return False
            key = ec.EllipticCurvePublicNumbers(_int(jwk["x"]), _int(jwk["y"]), curve()).public_key()
            r, s = int.from_bytes(signature[:size], "big"), int.from_bytes(signature[size:], "big")
            key.verify(encode_dss_signature(r, s), data, ec.ECDSA(digest()))
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return False
    return True


@plugin("http", default=True)
class HttpOidcClient(OidcClient):
    timeout = 5

    def _call(self, req: urllib.request.Request) -> dict[str, Any]:
        if not req.full_url.startswith("https://"):
            raise ProviderError("providers are reached over https only")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 - https checked above
                body = resp.read(MAX_BYTES + 1)
        except (urllib.error.URLError, OSError) as exc:
            raise ProviderError(type(exc).__name__) from None
        if len(body) > MAX_BYTES:
            raise ProviderError("answer too large")
        try:
            doc = json.loads(body)
        except ValueError:
            raise ProviderError("answer is not JSON") from None
        if not isinstance(doc, dict):
            raise ProviderError("answer is not a JSON object")
        return doc

    def get_json(self, url: str) -> dict[str, Any]:
        return self._call(urllib.request.Request(url, headers={"Accept": "application/json",
                                                              "User-Agent": "siliconie-identity"}))

    def post_form(self, url: str, form: dict[str, str], headers: dict[str, str]) -> dict[str, Any]:
        return self._call(urllib.request.Request(
            url, data=urllib.parse.urlencode(form).encode(), method="POST",
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded",
                     "User-Agent": "siliconie-identity", **headers}))

    def verify_signature(self, id_token: str, jwks: dict[str, Any]) -> dict[str, Any]:
        parts = id_token.split(".")
        try:
            if len(parts) != 3:
                raise ValueError
            header, claims, signature = json.loads(_b64(parts[0])), json.loads(_b64(parts[1])), _b64(parts[2])
        except (ValueError, TypeError):
            raise Rejected("id_token", "malformed") from None
        if not isinstance(header, dict) or not isinstance(claims, dict):
            raise Rejected("id_token", "malformed")
        alg = header.get("alg")
        if alg not in _ALGORITHMS:
            raise Rejected("id_token", "unsupported_algorithm")
        kid = header.get("kid")
        keys = [k for k in jwks.get("keys", []) if isinstance(k, dict)
                and k.get("kty") == _ALGORITHMS[alg][0] and k.get("use", "sig") == "sig"
                and k.get("alg", alg) == alg and (kid is None or k.get("kid") == kid)]
        if not keys:
            raise Rejected("id_token", "unknown_key")
        data = f"{parts[0]}.{parts[1]}".encode()
        if any(_verify(alg, k, data, signature) for k in keys):
            return claims
        raise Rejected("id_token", "bad_signature")
